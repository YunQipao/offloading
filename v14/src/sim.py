"""Build the matched simulation from the pinned v11 adapter sources."""
from pathlib import Path
import subprocess
build=Path('../v11/src/build.py').read_text().replace("Path('src/'+f)","Path('../v11/src/'+f)").replace("exec(src('engine.py'))","exec(src('engine.py').split('subprocess.run(')[0])")
ns={}
exec(build,ns)
d,patch=ns['d'],ns['patch']
s=(d/'policy.hpp').read_text()
s=patch(s,'struct Planner{','inline array<int,32> positive_delta{};\nstruct Planner{')
s=patch(s,'Plan best=once(0,0);',Path('src/short.inc').read_text()+'\n        Plan best=once(0,0);')
# Zhu buys reads after dynamic selection. Only completed snapshot replies
# are exposed. Recompute LPT with the selected query delay.
s=patch(s,'Time now;\n    bool gate;', 'mutable Time now;\n    bool gate;')
s=patch(s,'for(int pos=0;pos<n;pos++){','Time released=now;\n        for(int pos=0;pos<n;pos++){\n            now=released;')
s=patch(s,'auto&j=jobs[i];int d=j.dst;\n            if(gate&&impossible','''auto&j=jobs[i];int d=j.dst;
            if(F.zhu&&F.own){
                vector<Time> weights;
                for(auto& b:j.blocks)if(!s.live.count(b.key))weights.push_back(b.cpu);
                sort(weights.rbegin(),weights.rend());
                if(!weights.empty()&&Time(weights.size())*1000<=weights.front()){
                    for(auto& b:j.blocks)if(!s.live.count(b.key)&&!F.read.count(b.key)){
                        Time w=(1000LL*cfg.ratio[d]+999)/1000;
                        auto& cpu=s.res[3*d];Time q=cpu.gap(now,w);
                        if(q+w>min(released+40000,j.due))continue;
                        cpu.add(q,w);F.charged+=1000;now=q+w;
                        F.read[b.key]={F.snapshot.at(b.key),now};
                    }
                }
                for(auto& b:j.blocks)if(F.read.count(b.key))now=max(now,F.read.at(b.key).second);
                vector<Time> t(cfg.n);
                for(int v=0;v<cfg.n;v++)t[v]=s.res[3*v].tail(now);
                horizon=now;
                for(auto w:weights){
                    int v=d;
                    for(int r=1;r<cfg.n;r++)if(t[(d+r)%cfg.n]<t[v])v=(d+r)%cfg.n;
                    t[v]+=(w*cfg.ratio[v]+999)/1000;horizon=max(horizon,t[v]);
                }
            }
            if(gate&&impossible''')
s=patch(s,'auto&b=j.blocks[bi];int d=j.dst;', '''auto b=j.blocks[bi];int d=j.dst;
        if(F.zhu&&F.own&&F.read.count(b.key))b.mask=F.read.at(b.key).first;''')
# Avoid an invalid early certificate when a paid Zhu mask is kept outside b.
s=patch(s,'if(gate&&impossible(s,i))','if(gate&&!(F.own&&F.zhu)&&impossible(s,i))')
s=patch(s,'F.option!="fallback"','F.option!="fallback"&&F.option!="eft"')
s=s.replace('inline array<int,32> positive_delta','inline Time readwork=1000; inline array<int,32> positive_delta').replace('1000LL*cfg.ratio','readwork*cfg.ratio').replace('F.charged+=1000','F.charged+=readwork').replace('weights.size())*1000','weights.size())*readwork')
s=patch(s,'Time base=0,extra=0','Time service=0,base=0,extra=0')
s=patch(s,'reserve(3*v,x.start,cfg.work(b,v));','reserve(3*v,x.start,cfg.work(b,v));a.service+=cfg.work(b,v);')
s=patch(s,'F.charged+=readwork;', 'F.charged+=readwork;F.read_us+=w;')
(d/'policy.hpp').write_text(s)
a=(d/'adapters.hpp').read_text()
a=patch(a,'string option;', '''map<int,unsigned> snapshot;
    map<int,pair<unsigned,Time>> read;
    Time charged=0;
    string option;''')
a=patch(a,'work/refs,true','work/refs,!F.own')
a=patch(a,'double work=0;int refs=0;','double work=0;int refs=0;set<pair<int,int>> dest;')
a=patch(a,'if(v!=j.dst)dist[k][v]+=b.out_bytes/1000.;','''if(v!=j.dst&&(!F.own||!dest.count({k,j.dst})))dist[k][v]+=b.out_bytes/1000.;
                dest.insert({k,j.dst});''')
a=patch(a,'Time charged=0;', 'Time charged=0,read_us=0;')
a=patch(a,'option!="all";','option!="all"&&option!="aligned";')
(d/'adapters.hpp').write_text(a)
s=(d/'bench.cpp').read_text()
# Preserve the true input class for non-reusable versions. Unique id order
# remains unchanged, no requests are added or removed.
s=patch(s,'key=unique++;','key=2000000+125*(unique++-2000000)+key;')
s=patch(s,'map<int,unsigned> paid;', '''map<int,unsigned> paid;
            bool shared=(name=="swift"||name=="lite"||name=="one"||name=="shared")&&F.option!="single";
            F.snapshot.clear();F.read.clear();F.charged=0;''')
s=patch(s,'int site=j.dst;', '''if(shared&&paid.count(b.key)){b.mask=paid.at(b.key);continue;}
                if(F.zhu&&F.own){
                    auto& mask=F.snapshot[b.key];
                    for(int v=0;v<c.n;v++){
                        auto it=cc[v].store.find(b.key);
                        if(it!=cc[v].store.end()&&it->second.expire>=now+40000)mask|=1u<<v;
                    }
                    continue;
                }
                int site=j.dst;''')
s=patch(s,'if(F.own&&!F.he)paid','if(shared||(F.own&&!F.he))paid')
s=patch(s,'auto p=planner.solve();','auto p=planner.solve();m.query+=F.charged;')
s=s.replace('1000LL*c.ratio','readwork*c.ratio').replace('m.query+=1000','m.query+=readwork').replace('he::ws=F.own?5.:25.;','readwork=200*atoi(getenv("MC"));assert(readwork>0);he::ws=F.own?readwork/200.:25.;')
s=patch(s,'Time maint=0,','Time service=0,thread_ns=0,maint=0,')
s=patch(s,'using Wall=',"""#include <time.h>
static Time thread_clock(){
    timespec ts{};if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&ts))abort();
    return Time(ts.tv_sec)*1000000000+ts.tv_nsec;
}
using Wall=""")
s=patch(s,'auto start=Wall::now();','auto cpu_start=thread_clock();auto start=Wall::now();')
s=patch(s,'F.charged=0;', 'F.charged=F.read_us=0;')
s=patch(s,'he::ws=F.own?', 'he::ws=(F.own||F.option=="aligned")?')
s=patch(s,'if(F.own&&F.he){adv.prepare(jobs,at,name,cc);F.placement.clear();}', 'if(F.own&&F.he){auto begin=Wall::now();adv.prepare(jobs,at,name,cc);F.placement.clear();m.plan+=ns(begin);}')
s=patch(s,'m.query+=readwork;', 'm.query+=readwork;m.service+=w;')
s=patch(s,'m.cpu+=a.base;', 'm.service+=a.service+F.read_us;m.cpu+=a.base;')
s=patch(s,'m.dec.push_back(ns(start));','m.dec.push_back(ns(start));m.thread_ns+=thread_clock()-cpu_start;')
s=patch(s,'<<m.plan+m.maint<<','<<m.service<<","<<m.thread_ns<<","<<m.maint<<","<<m.plan<<')
s=patch(s,'batches,plan_ns,','batches,service_us,controller_ns,maint_ns,plan_ns,')
(d/'bench.cpp').write_text(s)
subprocess.run('g++ -O3 -Wall -std=c++17 -I../v9/src bin/sim/bench.cpp -o bin/sim/bench'.split(),check=True)
