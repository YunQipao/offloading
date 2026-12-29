#pragma once
#include "api.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <numeric>
#include <tuple>
#include <map>
#include <utility>
#include <cmath>
#include <cstdint>
namespace top9 {
using std::vector;
using std::max;
using std::min;
using Order=vector<int>;
using Slot=std::pair<Time,Time>;
constexpr Time INF=1LL<<57;
struct Calendar {
    vector<Slot> slots;
    Time tail(Time t)const{return slots.empty()?t:max(t,slots.back().second);}
    void expire(Time t){
        auto x=std::find_if(slots.begin(),slots.end(),[&](Slot s){return s.second>t;});
        slots.erase(slots.begin(),x);
    }
    Time gap(Time t,Time w,bool append=false)const{
        if(!w||slots.empty()||slots.back().second<=t)return t;
        if(append)return tail(t);
        for(const auto&s:slots){
            if(s.first>=t+w)break;
            t=max(t,s.second);
        }
        return t;
    }
    Time busy(Time a,Time b)const{
        Time c=0;for(auto s:slots)if(s.first<b)c+=max(0LL,min(b,s.second)-max(a,s.first));else break;return c;
    }
    void add(Time t,Time w){
        if(!w)return;
        auto i=std::lower_bound(slots.begin(),slots.end(),Slot{t,0});
        assert(i==slots.begin()||(i-1)->second<=t);
        assert(i==slots.end()||i->first>=t+w);
        slots.insert(i,{t,t+w});
    }
    void undo(Time t,Time w){
        auto i=std::lower_bound(slots.begin(),slots.end(),Slot{t,0});
        assert(i!=slots.end()&&i->first==t&&i->second==t+w);
        slots.erase(i);
    }
};
struct Config {
    int n=10,mbps=10;
    bool append=false;
    Time prop=0;
    // Nominal CPU microseconds multiplied by a site-specific ratio.
    std::array<int,32> ratio;
    Config(){ratio.fill(1000);}
    Time work(const Block& b,int d)const{return (b.cpu*ratio[d]+999)/1000;}
    Time wire(int bytes)const{return (8LL*bytes+mbps-1)/mbps;}
};
struct Root{int node,idx;Time ready;};
struct Supply{Root root[2];int count=0;};
struct State{
    vector<Calendar> res;
    std::map<int,Supply> live;
    Time budget=0,used=0;
    explicit State(int n=10):res(3*n){}
    void expire(Time now){
        for(auto&x:res)x.expire(now);
        for(auto it=live.begin();it!=live.end();){
            auto&z=it->second;int n=0;
            for(int i=0;i<z.count;i++)if(z.root[i].ready>now){
                z.root[n]=z.root[i];z.root[n++].idx=-2;
            }
            z.count=n;
            if(!n)it=live.erase(it);else ++it;
        }
    }
    Time pair_gap(int from,int to,Time at,Time width,const Config& c)const{
        if(!width||from==to)return at;
        const auto& tx=res[3*from+2];const auto& rx=res[3*to+1];
        for(;;){
            auto p=tx.gap(at,width,c.append),q=rx.gap(p,width,c.append);
            if(p==q)return p;
            at=q;
        }
    }
};
struct Choice {
    int site=-1,idx=-1;
    bool hit=false,copy=false;
    Time upload=0,start=0,ready=0,download=0,end=INF;
    Time value=INF;
};
struct Stats{
    Time base=0,extra=0,up=0,down=0,tx=0,elapsed=0;
    int hits=0,joins=0,copies=0;
};
struct Plan:Decision {
    State state;
    Stats stats;
    vector<Time> finish;
    Order order;
    int good=0,latewait=0,failConflict=0,branches=0,groupCalls=0;
    explicit Plan(const State&s):state(s){}
};
struct Undo{int r;Time start,dur;};
struct Planner{
    const vector<Job>& jobs;
    const Config& cfg;
    State original;
    Time now;
    bool gate;
    std::string mode;
    vector<Time> works,remaining;
    std::map<int,int> freq;
    int n;
    Planner(const vector<Job>&j,const Config&c,const State&s,Time t,bool g,const std::string&label):
        jobs(j),cfg(c),original(s),now(t),gate(g),mode(label),n(int(j.size())){
        original.expire(t);works.assign(n,0);remaining.assign(n,0);
        for(int i=0;i<n;i++){
            const auto& job=jobs[i];assert(job.dst>=0&&job.dst<cfg.n);
            for(auto&b:job.blocks){
                assert(b.cpu>0&&b.in_bytes>=0&&b.out_bytes>0);
                original.budget+=b.cpu;works[i]+=cfg.work(b,job.dst);
                if(!(b.mask&(1u<<job.dst)))remaining[i]+=cfg.work(b,job.dst);
                ++freq[b.key];
            }
        }
    }
    // opt=0 earliest delivery, 1 favors port-heavy local items, 2 shared keys,
    // 3 chooses the least expensive feasible path. All use actual reservations.
    Choice route(const State&s,int ji,int bi,int opt,bool copyAllowed,bool preferLocal,int& waits)const{
        auto&j=jobs[ji];auto&b=j.blocks[bi];int d=j.dst;
        Choice best;
        auto it=s.live.find(b.key);
        const Supply* live=it==s.live.end()?nullptr:&it->second;
        auto input=cfg.wire(b.in_bytes),output=cfg.wire(b.out_bytes);
        auto consider=[&](Choice x){
            int v=x.site;
            x.download=s.pair_gap(v,d,x.ready,output,cfg);
            x.end=x.download+(v==d?0:output+cfg.prop);
            x.value=x.end;
            if(x.end<=j.due&&opt){
                Time wire=v==d?0:output+((x.hit||x.idx!=-1)?0:input);
                if(opt==1 && preferLocal && v==d)x.value=now-1;
                if(opt==2&&freq.at(b.key)>1 && !live && !b.mask){
                    // Shared-result seeds: prefer CPU availability over first receiver ETA.
                    x.value=(2*x.ready+x.end)/3;
                }
                if(opt==3){
                    Time work=(x.hit||x.idx!=-1)?0:cfg.work(b,v);
                    x.value=now+(x.end-now)/4+wire+work/3;
                }
                if(x.end<=j.due)x.value=min(j.due,x.value);
            }
            auto rank=[d](const Choice&u){return std::make_tuple(u.value,u.end,!u.hit,u.idx==-1,u.site!=d,u.site);};
            if(rank(x)<rank(best))best=x;
        };
        if(b.mask&(1u<<d)){Choice x;x.site=d;x.hit=true;x.ready=now;consider(x);return best;}
        for(unsigned mask=b.mask;mask;mask&=mask-1){
            Choice x;x.site=__builtin_ctz(mask);x.hit=true;x.ready=now;consider(x);
        }
        if(live){
            for(int k=0;k<live->count;k++){
                Root r=live->root[k];Choice x;x.site=r.node;x.idx=r.idx;x.ready=r.ready;consider(x);
            }
            if(best.end>j.due)waits++;
            if(!copyAllowed||live->count>=2||5*(s.used+b.cpu)>s.budget)return best;
            if(best.end<=j.due && !(opt==2&&freq.at(b.key)>=2&&best.site!=d))return best;
        }
        for(int v=0;v<cfg.n;v++){
            if(live&&v==live->root[0].node)continue;
            Choice x;x.site=v;x.copy=live!=nullptr;
            x.upload=s.pair_gap(d,v,now,input,cfg);
            auto ready=x.upload+(v==d||!input?0:input+cfg.prop);
            x.start=s.res[3*v].gap(ready,cfg.work(b,v),cfg.append);
            x.ready=x.start+cfg.work(b,v);
            if(x.copy&&x.ready>j.due)continue;
            auto saved=best;consider(x);
            if(x.copy&&best.end>j.due)best=saved;
        }
        return best;
    }
    // Optimistic CPU/ingress packing certificate; assume all shared work free.
    bool impossible(const State&s,int i)const{
        auto&j=jobs[i];int d=j.dst;
        if(now>j.due)return true;
        Time c=j.due-now-s.res[3*d].busy(now,j.due);
        Time r=j.due-now-s.res[3*d+1].busy(now,j.due);
        vector<std::pair<Time,Time>> z;Time sumc=0,sumr=0;
        for(auto&b:j.blocks){
            if((b.mask&(1u<<d))||s.live.count(b.key)||freq.at(b.key)>1)continue;
            Time cpu=cfg.work(b,d),rx=cfg.wire(b.out_bytes);
            if(cpu>c&&rx>r)return true;
            z.push_back({cpu,rx});sumc+=cpu;sumr+=rx;
        }
        if(sumc<=c||sumr<=r)return false;
        // Fractional relaxation: maximize avoided ingress per local CPU microsecond.
        std::sort(z.begin(),z.end(),[](auto a,auto b){return a.second*b.first>b.second*a.first;});
        for(auto a:z){
            if(a.first>c)return (sumr-r)*a.first>c*a.second;
            c-=a.first;sumr-=a.second;
        }
        return false;
    }
    Order sorted(int kind)const{
        Order o(n);std::iota(o.begin(),o.end(),0);
        auto key=[&](int i){
            if(kind==0)return Time(i);
            if(kind==1)return jobs[i].due;
            if(kind==2)return works[i];
            if(kind==3)return jobs[i].due-works[i];
            if(kind==4)return remaining[i];
            if(kind==5)return -remaining[i];
            return jobs[i].due-remaining[i]/2;
        };
        std::stable_sort(o.begin(),o.end(),[&](int i,int j){return key(i)<key(j);});
        if(kind==7){
            // Moore-Hodgson on the local-only surrogate, defer displaced tasks.
            o=sorted(1);vector<Time> sum(cfg.n);vector<bool> skip(n);
            for(int i:o){
                int d=jobs[i].dst;sum[d]+=remaining[i];
                if(now+sum[d]>jobs[i].due){
                    int worst=i;
                    for(int k:o){if(k==i)break;if(jobs[k].dst==d&&!skip[k]&&remaining[k]>remaining[worst])worst=k;}
                    sum[d]-=remaining[worst];skip[worst]=true;
                }
            }
            std::stable_partition(o.begin(),o.end(),[&](int i){return !skip[i];});
        }
        return o;
    }
    Plan run(Order order,int opt,bool raw=false)const{
        Plan p(original);p.order=order;p.finish.assign(n,INF);
        auto&s=p.state;auto&a=p.stats;
        vector<Undo> log;vector<int> roots;
        auto reserve=[&](int k,Time t,Time w){if(w){s.res[k].add(t,w);log.push_back({k,t,w});}};
        for(int i:order){
            auto&j=jobs[i];int d=j.dst;
            if(gate&&impossible(s,i)){p.rejected.push_back(i);continue;}
            auto snap=a;auto used=s.used;size_t count=p.actions.size();
            log.clear();roots.clear();
            Order ids(j.blocks.size());std::iota(ids.begin(),ids.end(),0);
            if(!raw)std::stable_sort(ids.begin(),ids.end(),[&](int u,int v){
                auto&x=j.blocks[u];auto&y=j.blocks[v];
                if(opt==1)return Time(x.out_bytes)*y.cpu>Time(y.out_bytes)*x.cpu;
                if(opt==2&&freq.at(x.key)!=freq.at(y.key))return freq.at(x.key)>freq.at(y.key);
                return x.cpu>y.cpu;
            });
            Time end=now,localBudget=max(0LL,j.due-now-s.res[3*d].busy(now,j.due));
            for(int k:ids){
                auto&b=j.blocks[k];
                bool local=!(b.mask&(1u<<d)) && cfg.work(b,d)<=localBudget;
                auto x=route(s,i,k,opt,mode!="none"&&mode!="edf0",local,p.latewait);
                int v=x.site;assert(v>=0);
                if(x.hit)a.hits++;
                else if(x.idx!=-1)a.joins++;
                else{
                    if(d!=v&&b.in_bytes){
                        auto w=cfg.wire(b.in_bytes);
                        reserve(3*d+2,x.upload,w);reserve(3*v+1,x.upload,w);a.up+=b.in_bytes;a.tx+=w;
                    }
                    reserve(3*v,x.start,cfg.work(b,v));
                    if(v==d)localBudget-=cfg.work(b,d);
                    auto&g=s.live[b.key];assert(g.count<2);
                    g.root[g.count++]={v,int(p.actions.size()),x.ready};
                    roots.push_back(b.key);
                    if(x.copy){a.extra+=b.cpu;s.used+=b.cpu;a.copies++;}else a.base+=b.cpu;
                }
                if(v!=d){
                    auto w=cfg.wire(b.out_bytes);
                    reserve(3*v+2,x.download,w);reserve(3*d+1,x.download,w);
                    a.down+=b.out_bytes;a.tx+=w;
                }
                p.actions.push_back({i,k,v,x.hit,x.copy,x.idx,x.upload,x.start,x.download});
                end=max(end,x.end);
                if(gate&&end>j.due)break;
            }
            if(gate&&end>j.due){
                for(auto it=log.rbegin();it!=log.rend();++it)s.res[it->r].undo(it->start,it->dur);
                for(int key:roots)if(--s.live.at(key).count==0)s.live.erase(key);
                p.actions.resize(count);a=snap;s.used=used;p.rejected.push_back(i);p.failConflict++;
            }else{
                p.good+=end<=j.due;p.finish[i]=end;a.elapsed+=end-now;
            }
        }
        assert(s.used*5<=s.budget);
        assert(!gate||p.good+int(p.rejected.size())==n);
        return p;
    }
    // Complete schedules only. The tie breaker never pays extra missed jobs.
    auto rank(const Plan&p)const{
        const auto&a=p.stats;
        return std::make_tuple(-p.good,a.extra,a.elapsed,a.up+a.down,a.base);
    }
    Plan solve()const{
        int calls=0,branches=0,groups=0;
        auto once=[&](int kind,int opt){++calls;return run(sorted(kind),opt,kind==0&&opt==0);};
        if(mode=="edf"||mode=="edf0"||mode=="spt"||mode=="lax"||mode=="moore"||mode=="lpt"){
            int k=mode=="spt"?4:mode=="lax"?3:mode=="moore"?7:mode=="lpt"?5:1;
            Plan p=once(k,0);p.trials=calls;return p;
        }
        Plan best=once(0,0);
        auto keep=[&](Plan p){if(rank(p)<rank(best))best=std::move(p);};
        for(int k=1;k<=3;k++)keep(once(k,0));
        bool urgent=best.good<n;
        bool shared=false;for(auto&x:freq)if(x.second>=2){shared=true;break;}
        bool contested=best.latewait>0||(shared&&n-best.good>=2);
        if(mode=="group"||mode=="all"||((mode=="adaptive"||mode=="switch")&&urgent&&contested)){
            groups=1;keep(once(1,2));keep(once(4,2));
        }
        if(mode=="port"||mode=="all"||((mode=="adaptive"||mode=="portswitch")&&best.good<n)){
            branches=1;
            keep(once(4,1));keep(once(1,1));keep(once(7,3));
        }
        if(mode=="adaptive"&&best.good<n&&n>=3&&best.failConflict){
            // A rejected request is promoted ahead of earlier reservations
            // in this arrival only. No already committed interval is removed.
            Order o=best.order;
            int k=*std::min_element(best.rejected.begin(),best.rejected.end(),[&](int a,int b){return remaining[a]<remaining[b];});
            auto pos=std::find(o.begin(),o.end(),k);
            std::rotate(o.begin(),pos,pos+1);
            ++calls;keep(run(o,3));
        }
        best.trials=calls;best.branches=branches;best.groupCalls=groups;
        return best;
    }
};
inline Decision choose(const vector<Job>&jobs,const vector<Site>&sites,int mbps,Time now,std::string mode,bool gate){
    Config c;c.n=int(sites.size());c.mbps=mbps;
    State s(c.n);
    for(int i=0;i<c.n;i++){
        auto a=sites[i];s.res[3*i].add(now,max(0LL,a.cpu-now));
        s.res[3*i+1].add(now,max(0LL,a.rx-now));
        s.res[3*i+2].add(now,max(0LL,a.tx-now));
    }
    auto p=Planner(jobs,c,s,now,gate,mode).solve();
    for(auto&x:p.actions)assert(x.parent>=-1);
    return {std::move(p.actions),std::move(p.rejected),p.trials};
}
}
