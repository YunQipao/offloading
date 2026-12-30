"""Generate isolated C++17 simulation using the project's existing optimization kernels."""
from pathlib import Path
import subprocess
def patch(s,x,y):
    assert s.count(x)==1,x
    return s.replace(x,y)
d=Path('bin/sim')
d.mkdir(parents=True,exist_ok=True)
he=Path('../src/he.hpp').read_text()
ama=Path('../v8/src/amadeo8.hpp').read_text()
z=Path('../src/zhu.hpp').read_text()
kernels='''#include <deque>
#include <random>
#include <limits>
#include <set>
#include <iostream>
#include <chrono>
#include <numeric>
#include <map>
#include <algorithm>
#include <array>
#include <cassert>
#include "api.hpp"
using namespace std;
using i64=long long;
struct BEnv{
    array<int,10> mhz{},prop{},space{};
    array<int,5> work{};
    vector<int> cls,size;
    int total=0;
};
''' + he[he.index('namespace he{'):he.index('vector<Frame> exact_rates')].replace('K=50,T=60','K=50,T=12')+he[he.index('struct Hit {'):]+'\n'+ama[ama.index('namespace amadeo8'):ama.index('struct Amadeo8')]+'\nnamespace zhu{\n'+z[z.index('struct Item{'):z.index('struct Reservation')]+ '\n}\n'
s=Path('../v9/src/policy.hpp').read_text()
s=patch(s,'struct Choice {','}\n#include "adapters.hpp"\nnamespace top9 {\nstruct Choice {')
s=patch(s,'int& waits)const','int& waits,int preferred=-1)const')
s=patch(s,'if(opt==1 && preferLocal', '''if(opt==6){
                    if(x.hit)x.value=now-3;
                    else if(x.idx!=-1)x.value=now-2;
                    else if(v==preferred)x.value=now-1;
                }
                if(opt==1 && preferLocal''')
s=patch(s,'for(int i:order){','''for(int pos=0;pos<n;pos++){
            bool zhuMode=mode=="zhu"||mode=="zhucache";
            Time horizon=INF;
            if(zhuMode){
                int best=pos;
                for(int r=pos;r<n;r++){
                    auto &q=jobs[order[r]];
                    vector<Time> ready(cfg.n);
                    for(int v=0;v<cfg.n;v++)ready[v]=s.res[3*v].tail(now);
                    vector<Time> costs;
                    for(auto& b:q.blocks)if(!s.live.count(b.key))costs.push_back(b.cpu);
                    sort(costs.rbegin(),costs.rend());
                    Time h=now;
                    for(Time w:costs){
                        int v=q.dst;
                        for(int x=1;x<cfg.n;x++){
                            int u=(x+q.dst)%cfg.n;
                            if(ready[u]<ready[v])v=u;
                        }
                        ready[v]+=(w*cfg.ratio[v]+999)/1000;h=max(h,ready[v]);
                    }
                    if(h<horizon){best=r;horizon=h;}
                }
                rotate(order.begin()+pos,order.begin()+best,order.begin()+best+1);
            }
            int i=order[pos];''')
s=patch(s,'auto x=route(s,i,k,opt,mode!="none"&&mode!="edf0",local,p.latewait);','''int pref=-1;
                if(zhuMode){
                    Time high=-1,low=INF;int least=d;
                    for(int r=0;r<cfg.n;r++){
                        int v=(d+r)%cfg.n;Time t=s.res[3*v].tail(now);
                        if(t<low){low=t;least=v;}
                        if(t>high&&t+cfg.work(b,v)<=horizon){pref=v;high=t;}
                    }
                    if(pref<0)pref=least;
                }else if(mode=="he"||mode=="hecache"){
                    pref=adv.route(d,b.key%125/25);
                }else if(mode=="amadeo"&&adv.owner.count(b.key))pref=adv.owner.at(b.key);
                auto x=route(s,i,k,opt,mode!="none"&&mode!="edf0",local,p.latewait,pref);
                if(zhuMode)horizon=max(horizon,x.ready);''')
s=patch(s,'Plan best=once(0,0);',Path('src/guard.inc').read_text()+'''
        if(mode=="he"||mode=="hecache"||mode=="amadeo"||mode=="zhu"||mode=="zhucache"){
            auto q=once((mode=="zhu"||mode=="zhucache")?0:1,6);
            q.trials=calls;return q;
        }
        Plan best=once(0,0);''')
(d/'policy.hpp').write_text(kernels+s)
s=Path('../v9/src/bench.cpp').read_text()
s=patch(s,'name=label.substr','adv=Advice{};adv.init(c,x.seed);name=label.substr')
s=patch(s,'Planner planner(jobs','adv.prepare(jobs,at,name,cc);Planner planner(jobs')
s=patch(s,'double x=double(r.second)/b;', '''double x=double(r.second)/b;
                        if(name=="hecache"&&(adv.want[r.first]&(1u<<d)))x+=1;''')
s=patch(s,'while(a.used+e.size>cap){','''if(name=="zhucache"&&a.used+e.size>cap){
            vector<zhu::Item> items;
            for(auto&[id,q]:a.store)items.push_back({id,q.bytes/1000,
                tanh(max(0LL,q.expire-e.at)*1.e-6)*(a.history[id]+1.)*q.bytes});
            items.push_back({k,e.size/1000,tanh(24.)*(a.history[k]+1.)*e.size});
            auto keep=adv.knap.solve(items,cap/1000);
            if(find(keep.begin(),keep.end(),k)==keep.end()){if(!e.slow)a.credit+=e.size;return;}
            for(auto it=a.store.begin();it!=a.store.end();){
                if(find(keep.begin(),keep.end(),it->first)==keep.end()){
                    a.used-=it->second.bytes;it=a.store.erase(it);
                }else ++it;
            }
        }
        while(a.used+e.size>cap){''')
s=patch(s,'<<low<<","<<m.flags','''<<low<<","<<adv.pg.solved<<","<<adv.unstable<<","<<adv.moves<<","<<adv.proposals<<","<<adv.selected<<","<<adv.knap.calls<<","<<m.flags''')
s=patch(s,'worst,flags','worst,pgd,unstable,moves,proposals,placed,dp,flags')
s=patch(s,'Time n=0,all=0','Time maint=0,n=0,all=0')
s=patch(s,'auto keep=adv.knap.solve(items,cap/1000);','auto begin=Wall::now();auto keep=adv.knap.solve(items,cap/1000);m.maint+=ns(begin);')
s=patch(s,'<<m.plan<<','<<m.plan+m.maint<<')
(d/'bench.cpp').write_text(s)
subprocess.run('g++ -O3 -std=c++17 -Wall -Isrc -I../v9/src bin/sim/bench.cpp -o bin/sim/bench'.split(),check=True)
