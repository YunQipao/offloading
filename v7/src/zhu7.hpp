#pragma once
#include "common.hpp"
#include "zhu.hpp"
#include <unordered_map>

// Zhu et al. Algorithms 1 and 2, Eqs. 7-10 and 18-19 on the common hardware.
// All snapshots are of the previous completed batch, without a next-batch oracle.
struct Zhu7 : Common {
    struct Object {int key,mc,kb; i64 stamp;};
    struct Source {
        int v=-1; i64 ready=0;
        array<i64,10> arrival{};
    };
    bool pre;
    bool eager=false; // diagnostic, pay the first occurrence of each key upfront
    i64 work_seen=0,next_boundary=0,period=0;
    array<vector<Object>,10> residents;
    array<deque<Object>,10> produced;
    array<int,10> req{},refs{};
    array<unordered_map<int,int>,10> local;
    zhu::Knapsack pack;
    Zhu7(const Net& n,int seed,int cap,bool pre=true):Common(n,seed,cap),pre(pre){}

    double freq(int v,int k) const {
        auto it=local[v].find(k);
        return it==local[v].end()?0.:double(it->second)/req[v];
    }
    double saving(int v,int kb) const {
        return kb*.008*(1./net.mhz[v]+1./net.mbps);
    }
    // A cold system has no measured hit rates. Use the mean over observed
    // keys as a common initialization, not a forecast of the future catalogue.
    double estimate() const {
        double sum=0;int count=0;
        for(int v=0;v<10;v++)for(const auto &x:residents[v]){
            sum+=freq(v,x.key);count++;
        }
        if(count)return sum/count;
        for(int v=0;v<10;v++)if(req[v]){
            sum+=double(refs[v])/req[v]/local[v].size();count++;
        }
        return sum/max(count,1);
    }
    // VaRe-C, on this station's old objects plus locally completed computations.
    // Apply the common write credit after selecting the old/new capacity set.
    void retain(int v,i64 t,i64 edge,double prior) {
        auto &q=produced[v];auto &pool=residents[v];
        if(q.empty()||q.front().stamp>edge)return;
        vector<Object> candidates=pool;
        auto old=pool;
        while(!q.empty()&&q.front().stamp<=edge){
            auto x=q.front();q.pop_front();
            assert(x.stamp>t);
            if(x.kb>remaining(v,t))continue;
            auto it=find_if(candidates.begin(),candidates.end(),[&](auto &b){return b.key==x.key;});
            if(it==candidates.end())candidates.push_back(x);
            else *it=x;
        }
        vector<zhu::Item> items;
        for(int i=0;i<int(candidates.size());i++){
            auto &x=candidates[i];double age=max(0LL,t-x.stamp)*1e-6;
            double w=x.stamp>t?prior:freq(v,x.key);
            items.push_back({i,x.kb,tanh(TTL*1e-6-age)*w*saving(v,x.kb)});
        }
        auto ids=pack.solve(items,CAPACITY);
        stable_sort(ids.begin(),ids.end(),[&](int a,int b){
            return items[a].value*items[b].kb>items[b].value*items[a].kb;
        });
        pool.clear();int used=0;bool denied=false;
        for(int i:ids){
            auto x=candidates[i];
            if(x.stamp>t&&!charge(v,x.kb,t)){denied=true;continue;}
            pool.push_back(x);used+=x.kb;
        }
        // If there is no credit for a selected replacement, keeping a previous
        // resident in unused space costs no additional write.
        if(denied)for(auto x:old)if(used+x.kb<=CAPACITY){
            if(none_of(pool.begin(),pool.end(),[&](auto &b){return x.key==b.key;})){
                pool.push_back(x);used+=x.kb;
            }
        }
        assert(used<=CAPACITY);
        if(used>stats.peak_kb)stats.peak_kb=used;
    }
    // Descending (18). Put the most urgent refresh nearest the next clock
    // boundary. Only the already unreserved tail of this CPU is available.
    void refresh(int v,i64 t,i64 edge){
        auto &pool=residents[v];
        if(!pre||pool.empty()||cpu[v]>=edge||remaining(v,t)<=0)return;
        vector<pair<double,int>> priorities;
        double best=0;
        for(int i=0;i<int(pool.size());i++){
            auto &x=pool[i];
            double gain=freq(v,x.key)*TTL*1e-6*saving(v,x.kb);
            priorities.push_back({gain,i});best=max(best,gain);
        }
        for(auto &[score,i]:priorities){
            auto slack=TTL-max(0LL,t-pool[i].stamp);assert(slack>0);
            score=-1./((1.+exp(best-score))*slack);
        }
        sort(priorities.begin(),priorities.end());
        i64 cursor=edge;
        vector<int> todo;
        for(auto [score,i]:priorities){
            auto &x=pool[i];
            i64 start=cursor-net.cpu(x.mc,v);
            if(start<max(t,cpu[v])||5*(stats.pre_mc+x.mc)>work_seen)continue;
            if(!charge(v,x.kb,t))continue;
            assert(start>=x.stamp);
            stats.pre_mc+=x.mc;stats.pre_count++;
            cursor=start;todo.push_back(i);
        }
        for(auto it=todo.rbegin();it!=todo.rend();it++){
            auto &x=pool[*it];cursor=compute(v,cursor,x.mc);x.stamp=cursor;
        }
        assert(cursor==edge&&stats.pre_mc*5<=work_seen);
    }
    int cached(int key,int dst) const {
        int source=-1;
        for(int v=0;v<10;v++)for(auto &x:residents[v])if(x.key==key){
            if(v==dst)return v;
            if(source<0)source=v;
        }
        return source;
    }
    void batch(const Jobs& jobs,i64 t,i64 step){
        assert(step>0&&t>=next_boundary);
        next_boundary=t+step;period=step;
        advance(t);
        for(auto &pool:residents){
            pool.erase(remove_if(pool.begin(),pool.end(),[&](auto &x){
                assert(x.stamp<=t);
                return t-x.stamp>=TTL;
            }),pool.end());
        }
        const int count=int(jobs.size());
        vector<array<int,10>> order(count);
        vector<i64> done(count,t);
        vector<bool> scheduled(count);
        unordered_map<int,Source> allocated;
        for(int j=0;j<count;j++){
            const auto &x=jobs[j];int d=x.dst;
            req[d]++;refs[d]+=x.n;work_seen+=x.mc;
            for(int i=0;i<x.n;i++){local[d][x.b[i].key]++;order[j][i]=i;}
            stable_sort(order[j].begin(),order[j].begin()+x.n,[&](int a,int b){
                return x.b[a].mc>x.b[b].mc;
            });
        }
        unordered_map<int,i64> paid_at;
        if(eager)for(const auto &j:jobs)for(int i=0;i<j.n;i++){
            auto &b=j.b[i];
            if(!paid_at.count(b.key)){
                paid_at[b.key]=compute(j.dst,t,25);
                stats.queries++;
            }
        }
        // Both the virtual LPT and the actual packing use current readiness
        // as the origin. Scan equal loads cyclically from the entry station.
        auto lpt=[&](int k,i64 start,i64 ceiling){
            auto trial=cpu;for(auto &x:trial)x=max(start,x);
            const auto &a=jobs[k];i64 last=start;
            for(int i=0;i<a.n;i++){
                const auto &b=a.b[order[k][i]];
                if(allocated.count(b.key))continue;
                int u=a.dst;
                for(int r=1;r<10;r++){
                    int v=(a.dst+r)%10;
                    if(trial[v]<trial[u])u=v;
                }
                trial[u]+=net.cpu(b.mc,u);last=max(last,trial[u]);
                if(last>=ceiling)break;
            }
            return last;
        };
        for(int round=0;round<count;round++){
            // CoRe-S lines 1-10: recompute the virtual LPT score after each
            // selection. A prior owner removes its key from every remaining job.
            int j=-1;i64 horizon=numeric_limits<i64>::max();
            for(int k=0;k<count;k++)if(!scheduled[k]){
                i64 last=lpt(k,t,horizon);
                if(last<horizon){j=k;horizon=last;}
            }
            assert(j>=0);scheduled[j]=true;
            const auto &a=jobs[j];int d=a.dst;
            int k=0,longest=0;
            for(int i=0;i<a.n;i++)if(!allocated.count(a.b[i].key)){
                k++;longest=max(longest,a.b[i].mc);
            }
            // Lines 11-12. A paid read snapshots the batch-start directory.
            // Its result cannot influence dispatch before query completion.
            bool lookup=k&&k*net.cpu(25,d)<=net.cpu(longest,d);
            i64 ready=t;
            if(eager){
                lookup=k>0;
                for(int i=0;i<a.n;i++)if(!allocated.count(a.b[i].key))
                    ready=max(ready,paid_at.at(a.b[i].key));
            }else if(lookup)for(int i=0;i<k;i++){
                ready=compute(d,ready,25);stats.queries++;
            }
            // Rebase the horizon after paid lookup, before using its answer.
            // Otherwise retrieval delay could force all bins to miss a score
            // calculated from the earlier (uncharged) start.
            if(lookup)horizon=lpt(j,ready,numeric_limits<i64>::max());
            for(int i=0;i<a.n;i++){
                const auto &b=a.b[order[j][i]];
                auto &s=allocated[b.key];
                if(s.v>=0)stats.joins++;
                else{
                    s.v=lookup?cached(b.key,d):-1;
                    if(s.v>=0){stats.hits++;s.ready=ready;}
                    else{
                        // Lines 13-21. Choose the busiest bin that still fits.
                        int m=-1,least=d;
                        for(int r=0;r<10;r++){
                            int u=(d+r)%10;
                            auto load=max(cpu[u],ready);
                            if(load<max(cpu[least],ready))least=u;
                            if((m<0||load>max(cpu[m],ready))&&load+net.cpu(b.mc,u)<=horizon)m=u;
                        }
                        if(m<0)m=least;
                        s.v=m;s.ready=compute(m,ready,b.mc);
                        stats.base_mc+=b.mc;stats.offsite+=(m!=d);
                        horizon=max(horizon,s.ready);
                        produced[m].push_back({b.key,b.mc,b.kb,s.ready});
                    }
                }
                if(!s.arrival[d])s.arrival[d]=send(s.v,d,s.ready,b.kb);
                done[j]=max(done[j],s.arrival[d]);
            }
        }
        for(int i=0;i<count;i++)record(jobs[i],done[i]);
        const auto prior=estimate();
        for(int v=0;v<10;v++){
            retain(v,t,t+step,prior);
            if(t+step<END)refresh(v,t,t+step);
        }
        stats.dp_calls=pack.calls;stats.dp_scaled=pack.scaled;
    }
    // Settle local writes from overhanging computations. Late writes use the
    // last frame's residual credit. No speculative work after the last arrival.
    void drain(){
        while(any_of(produced.begin(),produced.end(),[](auto &q){return !q.empty();})){
            bool old=pre;pre=false;
            batch({},next_boundary,period);
            pre=old;
        }
        assert(total_mc==stats.base_mc+25*stats.queries+stats.pre_mc);
    }
};
