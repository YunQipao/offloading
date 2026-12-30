"""Build the sustained execution benchmark from the frozen v9 sources."""
from pathlib import Path
import subprocess
d=Path('bin')
d.mkdir(exist_ok=True)
src=Path('../v9/live')
def sub(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
policy=Path('../v9/src/policy.hpp').read_text()
policy=sub(policy,'Plan best=once(0,0);',Path('src/guard.inc').read_text()+'\n        Plan best=once(0,0);')
policy=sub(policy,'std::string mode,bool gate){','std::string mode,bool gate,const std::array<int,32>& ratios){')
policy=sub(policy,'Config c;c.n=int(sites.size());','Config c;c.ratio=ratios;c.n=int(sites.size());')
(d/'policy.hpp').write_text(policy)
s=(src/'machine.hpp').read_text()
s=sub(s,'struct Machine{','#include "predict.hpp"\nstruct Machine{\n    Forecast est;')
s=sub(s,'int pos=0;', 'int load=0;T predicted=0;int pos=0;')
s=sub(s,'?cost[o.k]:lookup[o.k]', '?T(cost[o.k]*est.factor(o.u,est.executing+!o.active)):lookup[o.k]')
s=sub(s,'Header h{int(o.kind)', '''if(o.kind==PACK){
                o.load=++est.executing;
                o.predicted=T(cost[o.k]*est.factor(o.u,o.load));
            }
            Header h{int(o.kind)''')
s=sub(s,'cpu_ns[o.kind]+=h.spent;', '''cpu_ns[o.kind]+=h.spent;
        if(o.kind==PACK)est.complete(o.u,o.k,o.load,o.predicted,o.out->ready-o.start);''')
(d/'machine.hpp').write_text(s)
s=(src/'stream.cpp').read_text()
# Release trace references exactly as in the v9 sustained run.
code=(src/'soak.py').read_text()
exec(code[code.index("s=swap(s,'assert(t"):code.index("(d/'soak.cpp')")],env:=dict(s=s,swap=sub))
s=env['s']
s=sub(s,'horizon(T(step)*f.size()){}','''horizon(T(step)*f.size()){
        est.mode=arm=="cold"?0:arm=="fixed"?1:arm=="pooled"?3:2;
    }''')
s=sub(s,'if(t>=b.at+wait_us)return true;', '''if(t>=b.at+wait_us)return true;
        if((arm=="bounded"||arm=="budget")&&t>=b.at+3000)return true;''')
s=sub(s,'wake=min(wake,f[j].at+wait_us);','wake=min(wake,f[j].at+((arm=="bounded"||arm=="budget")?3000:wait_us));')
s=sub(s,'auto p=top9::choose(b.jobs,sites,rate,t,arm,gate);','''std::array<int,32> ratios{};
        std::set<int> fresh;
        for(auto&x:b.jobs)for(auto&z:x.blocks)if(!z.mask)fresh.insert(z.key);
        int load=min(N,est.executing+int(fresh.size()));
        for(int v=0;v<N;v++)ratios[v]=int(1000*est.factor(v,load)+.5);
        string name=arm=="guard"||arm=="budget"?"guard":arm=="ar"?"adaptive":"direct";
        auto p=top9::choose(b.jobs,sites,rate,t,name,gate,ratios);''')
s=sub(s,'evicted,periods','evicted,periods,pack_count,service_us,ae_us,cold_ae_us,fixed_ae_us,light,mid,high')
s=sub(s,"<<r.frames<<", """<<r.frames<<','<<r.est.n<<','<<r.est.sum<<','<<r.est.abs_err<<','<<r.est.base_err<<','<<r.est.abs_fixed<<','<<r.est.seen[0]<<','<<r.est.seen[1]<<','<<r.est.seen[2]<<""")
s=sub(s,'RNG order(582902);','RNG order(726310);')
s=sub(s,'{{20000,32},{20000,120},{30000,32},{30000,120}}','{{20000,32},{20000,120}};if(slots>=1000)profiles.resize(1)')
s=sub(s,'for(string a:{"direct","none","port","group","adaptive"})for(bool g:{false,true})menu.emplace_back(a,g);','''for(string a:{"cold","fixed","pooled","direct","ar","guard","bounded","budget"})
        if(slots<1000||a=="direct"||a=="budget"||a=="bounded")menu.emplace_back(a,true);''')
(d/'live.cpp').write_text(s)
subprocess.run('g++ -O3 -Wall -std=c++17 -I../v9/src -I../v9/live -Ilive bin/live.cpp -o bin/runtime -lbz2 -lz'.split(),check=True)
