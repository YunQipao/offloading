// Reuse v5's event ordering, input checks, LRU admission and four baselines.
// No dev/holdout flag, ready/valid flag or source timing enters a decision.
#define main v5_sql_main_unused
#include "../../v5/src/sql.cpp"
#undef main
#include "adaptive.hpp"

namespace {
struct Observation {
    string split;
    int id;
    const Trace& a;
    i64 frames, same=0, twice=0, either=0;
    Observation(string group,int instance,const Trace& tr):split(group),id(instance),a(tr){
        frames=a.timeline.back().t/PERIOD_NS-a.timeline.front().t/PERIOD_NS+1;
        // This pass computes evaluation-only opportunity counts. The cache
        // simulation never sees its per-key counts.
        vector<int> completed(a.q.size());
        for(auto e:a.timeline){
            const auto& x=a.q[e.id];
            if(e.complete){++completed[x.key];continue;}
            if(!x.ready)continue;
            bool local=a.q[x.key].completion/PERIOD_NS==x.arrival/PERIOD_NS;
            assert(completed[x.key]>=1);
            same+=local;
            twice+=(completed[x.key]>=2);
            either+=(!local||completed[x.key]>=2);
        }
        assert(same<=a.ready&&twice<=either&&either<=a.ready);
    }
    void report(ostream& out,int cap,const Stats& s,i64 slow,i64 fast,
                const Dual* d=nullptr,double sum_share=0,i64 changes=0) const {
        i64 upper=a.ready;
        if(s.label=="density"||s.label=="cap")upper-=same;
        if(s.label=="lru2"||s.label=="fast"||s.label=="fixed"||s.label=="dual")upper=twice;
        if(s.label=="hybrid2")upper=either;
        assert(s.covered<=upper&&s.fill<=cap&&s.writes==slow+fast);
        out<<split<<','<<id<<','<<cap<<','<<s.label<<','<<a.q.size()<<','<<a.cached<<','
           <<a.valid<<','<<a.ready<<','<<s.covered<<','<<s.writes<<','<<frames<<','
           <<s.fill<<','<<s.max_frame<<','<<slow<<','<<fast<<','<<same<<','
           <<a.ready-same<<','<<twice<<','<<upper<<','<<frames-1<<',';
        if(d&&d->frames&&d->mode!="fast"){
            assert(d->frames==frames-1&&sum_share>=0&&sum_share<=d->frames);
            out<<sum_share/d->frames<<','<<double(d->protected_sum)/d->frames
               <<','<<changes<<','<<d->short_share;
        }else out<<",,,";
        out<<'\n';
    }
};

// Call the frozen implementation directly, including all of its assertions.
// Validate its compact CSV interface before attaching v6 diagnostics.
void baselines(ostream& out,const Observation& obs,int cap){
    ostringstream old;
    run(old,obs.a,cap);
    istringstream in(old.str());
    for(string name:{"lru","lru2","density","cap"}){
        string line;
        assert(getline(in,line));
        replace(line.begin(),line.end(),',',' ');
        istringstream row(line);
        int part,slots;
        i64 requests,cached,valid,ready,frames;
        Stats s{name};
        row>>part>>slots>>s.label>>requests>>cached>>valid>>ready
           >>s.covered>>s.writes>>frames>>s.fill>>s.max_frame;
        assert(row&&row.eof()&&part==obs.a.instance&&slots==cap&&s.label==name);
        assert(requests==i64(obs.a.q.size())&&cached==obs.a.cached&&valid==obs.a.valid
               &&ready==obs.a.ready&&frames==obs.frames);
        bool fast=(name=="lru"||name=="lru2");
        obs.report(out,cap,s,fast?0:s.writes,fast?s.writes:0);
    }
    assert(in.peek()==EOF);
}

// The v5 hybrid2 control maintains non-overlapping physical partitions.
// Promotion removes the fast copy but incurs no additional write.
void hybrid2(ostream& out,const Observation& obs,int slots){
    const auto& a=obs.a;
    const int n=a.q.size(),warm=3*slots/4;
    LRU fast(slots-warm,true,n);
    Placement slow(1,n);
    Stats s{"hybrid2"};
    vector<int> cls(n),unit(n,1),freq(n),total(n),seen;
    vector<unsigned char> prior(n);
    array<int,10> cap{};cap[0]=warm;
    array<double,5> den{};
    i64 slow_writes=0;
    auto peak=[&](){
        s.fill=max<i64>(s.fill,slow.active.size()+fast.index.size());
        assert(s.fill<=slots);
    };
    auto refresh=[&](){
        s.boundary();
        slow.observe(freq,seen,cls,den);
        auto benefit=[&](int k,int v,bool replica){
            assert(v==0&&!replica);
            return .08*slow.memory[k];
        };
        if(slow.update(unit,cap,benefit,.01,.08,0)){
            for(int k:slow.active)prior[k]=1;
            vector<int> next;
            int additions=0;
            for(int k:slow.history)if(slow.mask[k]){
                next.push_back(k);
                if(prior[k])continue;
                ++additions;
                auto it=fast.index.find(k);
                if(it==fast.index.end()){++slow_writes;s.write();}
                else {fast.recent.erase(it->second);fast.index.erase(it);}
            }
            for(int k:slow.active)prior[k]=0;
            slow.active.swap(next);
            assert(additions<=int(.08*warm)&&int(slow.active.size())<=warm);
            peak();
        }
        for(int k:seen)freq[k]=0;
        seen.clear();den[0]=0;
    };
    i64 period=a.timeline.front().t/PERIOD_NS;
    for(const auto& e:a.timeline){
        while(period<e.t/PERIOD_NS){refresh();++period;}
        const auto& x=a.q[e.id];
        int k=x.key;
        if(!e.complete){
            if(slow.mask[k]){assert(!fast.index.count(k));fast.hit[e.id]=1;}
            else fast.arrive(e.id,x);
            s.score(x,fast.hit[e.id]);
        }else{
            if(!freq[k]++)seen.push_back(k);
            den[0]++;++total[k];
            if(!slow.mask[k]){
                i64 before=fast.stats.writes;
                fast.complete(e.id,k,total[k]);
                s.write(fast.stats.writes-before);
                peak();
            }
        }
    }
    s.boundary();
    obs.report(out,slots,s,slow_writes,fast.stats.writes);
}

void adaptive(ostream& out,const Observation& obs,int slots,string mode){
    const auto& a=obs.a;
    Dual d(slots,mode);
    Stats s{mode};
    i64 period=a.timeline.front().t/PERIOD_NS,changes=0;
    double sum_share=0;
    for(const auto& e:a.timeline){
        while(period<e.t/PERIOD_NS){
            s.boundary();
            double before=d.short_share;
            auto plan=d.refresh();
            assert(int(plan.size())<=int(.08*slots));
            for(int k:plan)d.put_slow(k);
            s.write(d.total_written-s.writes);
            changes+=abs(before-d.short_share)>1e-12;
            sum_share+=d.short_share;
            ++period;
        }
        const auto& x=a.q[e.id];
        if(!e.complete){
            bool hit=d.has(x.key);
            s.score(x,hit);
            if(hit)d.touch(x.key);
        }else{
            // As with every other v6 caller, even a hit updates completion
            // history and can re-admit a key evicted during the query.
            d.finish(x.key);
            s.write(d.total_written-s.writes);
        }
    }
    s.boundary();s.fill=d.peak;
    assert(d.frames==obs.frames-1&&s.writes==d.total_written&&d.used<=slots);
    assert(d.slow_writes<=d.frames*int(.08*slots));
    obs.report(out,slots,s,d.slow_writes,d.fast_writes,&d,sum_share,changes);
}
}

int main(){
    ifstream in("checks/sql_manifest.csv");
    string line;
    assert(in&&getline(in,line));
    assert(line=="split,instance_id,event_id,requests,cached,valid,ready");
    ofstream out("results/sql.csv");
    assert(out);
    out<<setprecision(12);
    out<<"split,instance_id,capacity,method,requests,cached,valid,ready,covered,writes,frames,"
          "max_fill,max_frame_writes,slow_writes,fast_writes,same_30min,max_frame_hits,"
          "max_repeat_hits,policy_ceiling,refreshes,mean_short_share,mean_protected,"
          "share_changes,last_short_share\n";
    set<int> partitions;
    int dev=0,holdout=0;
    while(getline(in,line)){
        replace(line.begin(),line.end(),',',' ');
        istringstream row(line);
        string split;
        int id,part;
        i64 requests,cached,valid,ready;
        row>>split>>id>>part>>requests>>cached>>valid>>ready;
        assert(row&&row.eof()&&(split=="dev"||split=="holdout")&&0<=id&&id<200);
        assert(part==(split=="dev"?1000:2000)+id&&partitions.insert(part).second);
        if(split=="dev")++dev;else ++holdout;
        Trace trace(part);
        assert(requests==i64(trace.q.size())&&cached==trace.cached&&valid==trace.valid&&ready==trace.ready);
        Observation obs(split,id,trace);
        for(int cap:{256,1024}){
            baselines(out,obs,cap);
            hybrid2(out,obs,cap);
            for(string mode:{"dual","fixed","fast"})adaptive(out,obs,cap,mode);
        }
        cout<<split<<" "<<id<<" ready "<<ready<<" frame ceiling "<<ready-obs.same
            <<" second-use ceiling "<<obs.twice<<endl;
    }
    assert(in.eof()&&dev==11&&holdout==20);
    out.close();assert(out);
    return 0;
}
