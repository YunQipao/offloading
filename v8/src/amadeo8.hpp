#pragma once
#include "common.hpp"
#include <unordered_map>

// Amadeo et al., IEEE TMC 23(2), pp.1456-1471. Algorithm 1 is separated
// from the replay adapter so its original objective can be tested directly.
namespace amadeo8 {
struct Task {
    double rate, ttl, cycles, delay;   // lambda, Tmax (s), l_j, Dmax (s)
    vector<double> distance;           // sum of size * hops, per executor
    double demand() const { return rate/(1.+ttl*rate); } // (1)-(3)
    double data(int v) const { return demand()*distance[v]; } // (14)
    double cost(int v) const { return rate*distance[v]/cycles; } // (16)
};
struct Plan {
    vector<int> node;
    vector<double> load;
    int rejected=0;
};

// Each successful callback reserves an actual processor in replay mode.
// Native Algorithm 1 uses line 21 as printed. Optionally enforce Eq. (9)
// for previously accepted tasks, too, when deadlines are heterogeneous.
template<class Commit>
Plan place(const vector<Task>& tasks,const vector<double>& mu,double mean_cycles,
           Commit commit,bool protect_previous=false){
    const int n=int(mu.size()),m=int(tasks.size());
    assert(n>0&&mean_cycles>0);
    Plan p{vector<int>(m,-1),vector<double>(n)};
    vector<int> order(n),pos(m,0);
    vector<double> limit(n,numeric_limits<double>::infinity());
    iota(order.begin(),order.end(),0);
    stable_sort(order.begin(),order.end(),[&](int a,int b){return mu[a]<mu[b];});
    vector<vector<int>> best(m,order);
    for(int j=0;j<m;j++){
        const Task &x=tasks[j];
        assert(int(x.distance.size())==n&&x.rate>=0&&x.ttl>=0&&x.cycles>0);
        stable_sort(best[j].begin(),best[j].end(),[&](int a,int b){
            return x.cost(a)<x.cost(b);
        });
    }
    // A failed trial permanently removes this site from the task's list.
    // If there is no feasible cloud, exhausted tasks return -1 to the caller.
    int left=m;
    vector<int> top;
    while(left){
        for(int v:order){
            top.clear();
            for(int j=0;j<m;j++)
                if(p.node[j]<0&&pos[j]<n&&best[j][pos[j]]==v)top.push_back(j);
            stable_sort(top.begin(),top.end(),[&](int a,int b){
                return tasks[a].cost(v)>tasks[b].cost(v);
            });
            for(int j:top){
                const auto &x=tasks[j];
                const double load=p.load[v]+x.demand();
                const double spare=mu[v]/mean_cycles-load;
                const double bound=protect_previous?min(limit[v],x.delay):x.delay;
                if(spare>0.&&1./spare<bound&&commit(j,v)){
                    p.node[j]=v;
                    p.load[v]=load;
                    limit[v]=min(limit[v],x.delay);
                    --left;
                }else{
                    ++p.rejected;
                    if(++pos[j]==n)--left;
                }
            }
        }
    }
    return p;
}

inline Plan native(const vector<Task>& tasks,const vector<double>& mu,double mean_cycles,
                   bool protect_previous=false){
    return place(tasks,mu,mean_cycles,[](int,int){return true;},protect_previous);
}
} // namespace amadeo8

struct Amadeo8 : Common {
    struct BatchKey {
        int key,mc,kb,first,site=-1;
        i64 due,paid=0,ready=0;
        array<int,10> requests{};
        array<i64,10> arrival{};
        BatchKey(const Block& b,const Job& x):
            key(b.key),mc(b.mc),kb(b.kb),first(x.dst),due(x.due){}
    };
    struct Future {int site; i64 ready;};
    unordered_map<int,Future> running;
    array<deque<tuple<i64,int,int>>,10> completed;
    deque<pair<i64,int>> history;
    unordered_map<int,int> counts;
    vector<pair<int,int>> last_plan;   // newly scheduled (key,site), CPU order
    vector<pair<int,int>> last_wire;   // remote transfers (key,destination)
    bool skip_empty=false;             // appliance test, cold first batch only
    i64 assigned=0,fallback=0,rejected=0,refs=0,cycles=0;
    Amadeo8(const Net& n,int s,int c):Common(n,s,c){}

    // Writes are charged only at completion. Earliest-expiry eviction
    // reduces to FIFO for equal TTL. No uncharged fetched replicas.
    void settle(i64 t){
        for(int v=0;v<10;v++){
            auto &q=completed[v];
            while(!q.empty()&&get<0>(q.front())<=t){
                auto [when,key,kb]=q.front();q.pop_front();
                assert(running.at(key).site==v&&running.at(key).ready==when);
                running.erase(key);
                if(kb>CAPACITY||!charge(v,kb,when))continue;
                assert(!has(v,key));
                while(used[v]+kb>CAPACITY){
                    auto it=min_element(cache[v].begin(),cache[v].end(),
                        [](const auto& a,const auto& b){return a.second<b.second;});
                    assert(it!=cache[v].end());
                    drop(v,it->first);
                }
                sizes[v][key]=kb;cache[v][key]=when+TTL;
                used[v]+=kb;stats.peak_kb=max(stats.peak_kb,i64(used[v]));
            }
        }
        advance(t);
    }
    void batch(const Jobs& jobs,i64 t,i64 step){
        assert(step>0&&t>=now);
        last_plan.clear();last_wire.clear();
        const bool cold=skip_empty&&refs==0;
        settle(t);
        if(jobs.empty())return;
        while(!history.empty()&&history.front().first<=t-SPAN){
            int key=history.front().second;
            if(!--counts.at(key))counts.erase(key);
            history.pop_front();
        }
        vector<BatchKey> keys;
        unordered_map<int,int> id;
        for(const auto &j:jobs){
            assert(j.at<=t);
            for(int i=0;i<j.n;i++){
                const auto &b=j.b[i];
                auto [it,first]=id.emplace(b.key,int(keys.size()));
                if(first)keys.emplace_back(b,j);
                else ++stats.joins;
                auto &x=keys[it->second];
                assert(x.mc==b.mc&&x.kb==b.kb);
                x.due=min(x.due,j.due);
                ++x.requests[j.dst];++counts[x.key];
                history.emplace_back(t,x.key);
                ++refs;cycles+=x.mc;
            }
        }
        // One paid access per distinct version, as in the early-query Zhu
        // diagnostic. A paid batch snapshot is usable only after that read.
        for(auto &x:keys){
            if(cold){x.paid=t;continue;}
            x.paid=compute(x.first,t,25);
            ++stats.queries;
        }
        vector<amadeo8::Task> tasks;
        vector<int> index;
        const double seconds=min(SPAN,max(SECOND,t+step))*1e-6;
        for(int k=0;k<int(keys.size());k++){
            auto &x=keys[k];
            auto f=running.find(x.key);
            if(f!=running.end()){
                ++stats.joins;x.site=f->second.site;
                x.ready=max(x.paid,f->second.ready);
                continue;
            }
            for(int v=0;v<10;v++)if(has(v,x.key)){
                ++stats.hits;x.site=v;x.ready=x.paid;
                break;
            }
            if(x.site>=0)continue;
            // Each distinct consumer station receives the output only once.
            // Distance is 0 for local, 1 for any remote result, no other hops.
            int dests=count_if(x.requests.begin(),x.requests.end(),[](int a){return a>0;});
            vector<double> distance(10);
            for(int v=0;v<10;v++)distance[v]=double(x.kb)*(dests-int(x.requests[v]>0));
            tasks.push_back({counts.at(x.key)/seconds,TTL*1e-6,double(x.mc),
                             (x.due-t)*1e-6,std::move(distance)});
            index.push_back(k);
        }
        auto execute=[&](BatchKey& x,int v){
            assert(x.site<0&&v>=0&&v<10);
            x.site=v;x.ready=compute(v,x.paid,x.mc);
            stats.base_mc+=x.mc;
            stats.offsite+=(v!=x.first);
            running.emplace(x.key,Future{v,x.ready});
            completed[v].emplace_back(x.ready,x.key,x.kb);
            last_plan.emplace_back(x.key,v);
        };
        if(!tasks.empty()){
            vector<double> speed(net.mhz.begin(),net.mhz.begin()+10);
            auto plan=amadeo8::place(tasks,speed,double(cycles)/refs,[&](int a,int v){
                auto &x=keys[index[a]];
                // The M/M/1 model alone ignores finite queued reservations.
                if(max(cpu[v],x.paid)+net.cpu(x.mc,v)>x.due)return false;
                execute(x,v);
                ++assigned;
                return true;
            },true);
            rejected+=plan.rejected;
            // No unconstrained cloud in the shared-link benchmark. Preserve
            // all offered requests on real CPUs, even after deadline expiry.
            for(int a=0;a<int(tasks.size());a++)if(plan.node[a]<0){
                auto &x=keys[index[a]];
                int best=-1;
                i64 finish=numeric_limits<i64>::max();
                for(int v=0;v<10;v++){
                    const i64 ready=max(cpu[v],x.paid)+net.cpu(x.mc,v);
                    i64 last=ready;
                    for(int d=0;d<10;d++)if(x.requests[d]&&d!=v)
                        last=max(last,max(ready,lane[d])+net.wire(x.kb)+net.prop[d]);
                    if(last<finish){best=v;finish=last;}
                }
                execute(x,best);
                ++fallback;
            }
        }
        // Dispatch reservations in ready order; results with the same
        // version and destination use a single transfer inside this batch.
        vector<int> order(keys.size());iota(order.begin(),order.end(),0);
        stable_sort(order.begin(),order.end(),[&](int a,int b){return keys[a].ready<keys[b].ready;});
        for(int k:order){
            auto &x=keys[k];
            assert(x.site>=0&&x.ready>=x.paid);
            for(int d=0;d<10;d++)if(x.requests[d]){
                x.arrival[d]=send(x.site,d,x.ready,x.kb);
                if(d!=x.site)last_wire.emplace_back(x.key,d);
            }
        }
        for(const auto &j:jobs){
            i64 end=t;
            for(int i=0;i<j.n;i++)end=max(end,keys[id.at(j.b[i].key)].arrival[j.dst]);
            record(j,end);
        }
    }
    void drain(){
        settle(max(now,*max_element(cpu.begin(),cpu.end())));
        assert(running.empty()&&total_mc==stats.base_mc+25*stats.queries);
        assert(refs==stats.hits+stats.joins+assigned+fallback);
    }
};
