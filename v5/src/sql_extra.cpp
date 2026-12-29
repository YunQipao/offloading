// Retain the original trace parser, eligibility checks, LRU logic and event order.
// The included entry point is never called. The primary experiment is unchanged.
#define main sql_primary_entry_unused
#include "sql.cpp"
#undef main

namespace {
struct TwoTier {
    LRU fast;
    Stats all;
    i64 slow_writes=0;
    TwoTier(int slots,bool second,int n)
        : fast(slots/4,second,n), all{second?"hybrid2":"hybrid"} {}

    void refresh(const vector<int>& additions, int slow_size) {
        all.boundary();
        i64 added=0;
        for(int k:additions){
            auto it=fast.index.find(k);
            if(it==fast.index.end())++added;
            else {
                // Transfer ownership of the existing slot; no duplicate object.
                fast.recent.erase(it->second);
                fast.index.erase(it);
            }
        }
        slow_writes+=added; all.write(added);
        all.fill=max<i64>(all.fill,slow_size+fast.index.size());
        assert(fast.recent.size()==fast.index.size());
    }

    void arrive(int i,const Request&x,bool in_slow) {
        if(in_slow){
            assert(!fast.index.count(x.key));
            fast.hit[i]=1; // A slow hit cannot schedule a later miss fill.
        } else fast.arrive(i,x);
        all.score(x,fast.hit[i]);
    }

    void complete(int id,int key,int repeats,bool in_slow,int slow_size){
        if(in_slow)return;
        i64 before=fast.stats.writes;
        fast.complete(id,key,repeats);
        all.write(fast.stats.writes-before);
        all.fill=max<i64>(all.fill,slow_size+fast.index.size());
    }

    void report(ostream&out,const Trace&trace,int slots,i64 frames) {
        all.boundary();
        assert(all.fill<=slots&&all.covered<=trace.ready);
        assert(all.writes==slow_writes+fast.stats.writes);
        out<<trace.instance<<','<<slots<<','<<all.label<<','<<trace.q.size()<<','
           <<trace.cached<<','<<trace.valid<<','<<trace.ready<<','<<all.covered<<','
           <<all.writes<<','<<frames<<','<<all.fill<<','<<all.max_frame<<','
           <<slow_writes<<','<<fast.stats.writes<<'\n';
    }
};

void simulate(ostream&out,const Trace &trace,int slots) {
    const int n=trace.q.size(),warm=3*slots/4;
    assert(warm+slots/4==slots);
    TwoTier first(slots,false,n),second(slots,true,n);
    // Both methods use exactly the same decisions in the slow partition.
    Placement slow(1,n);
    vector<int> cls(n),size(n,1),freq(n),total(n),seen;
    array<int,10> cap{}; cap[0]=warm;
    array<double,5> den{};
    vector<unsigned char> prior(n);
    auto boundary=[&](){
        slow.observe(freq,seen,cls,den);
        auto benefit=[&](int k,int v,bool replica){
            assert(v==0&&!replica);
            return .08*slow.memory[k];
        };
        vector<int> additions;
        if(slow.update(size,cap,benefit,.01,.08,0)){
            for(int k:slow.active)prior[k]=1;
            vector<int> next;
            for(int k:slow.history)if(slow.mask[k]){
                next.push_back(k);
                if(!prior[k])additions.push_back(k);
            }
            for(int k:slow.active)prior[k]=0;
            slow.active.swap(next);
        }
        assert(int(additions.size())<=int(.08*warm));
        assert(int(slow.active.size())<=warm);
        for(auto* policy:{&first,&second}){
            policy->refresh(additions,slow.active.size());
            for(int k:slow.active)assert(!policy->fast.index.count(k));
        }
        for(int k:seen)freq[k]=0;
        seen.clear();den[0]=0;
    };
    const i64 start=trace.timeline.front().t/PERIOD_NS;
    i64 period=start;
    for(const auto& e:trace.timeline){
        while(period<e.t/PERIOD_NS){boundary();++period;}
        const auto&x=trace.q[e.id];
        int k=x.key;
        if(!e.complete){
            for(auto* policy:{&first,&second})policy->arrive(e.id,x,slow.mask[k]);
        } else {
            if(!freq[k]++)seen.push_back(k);
            den[0]++;++total[k];
            for(auto* policy:{&first,&second})
                policy->complete(e.id,k,total[k],slow.mask[k],slow.active.size());
        }
    }
    assert(accumulate(total.begin(),total.end(),0LL)==n);
    for(auto* policy:{&first,&second})policy->report(out,trace,slots,period-start+1);
}
}

int main(){
    ofstream out("runs/Real/sql_extra.csv");assert(out);
    out<<"instance_id,capacity,method,requests,cached,valid,ready,covered,writes,frames,max_fill,max_frame_writes,slow_writes,fast_writes\n";
    for(int id:{10,37,66,73,101,104,105,113,135,139,157}){
        Trace trace(id);
        for(int capacity:{256,1024})simulate(out,trace,capacity);
    }
    out.close();assert(out);
}
