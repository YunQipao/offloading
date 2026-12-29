"""Run from v8/quota. Use a private copy of v8's already generated headers."""
from pathlib import Path
import shutil, subprocess, os, hashlib, json
from contextlib import contextmanager
out=Path('_private')
out.mkdir(exist_ok=True)
paths=[*sorted(Path('../bin/include').glob('*.*')),Path('../src/choice8.hpp'),
       Path('../src/bench8.cpp'),Path('../../v7/src/common.hpp'),Path('../../v7/src/zhu7.hpp'),
       Path('../../v6/src/adaptive.hpp'),Path('../../v5/src/guard.hpp'),Path('service.hpp')]
for p in paths: shutil.copyfile(p,out/p.name)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def swap(a,b):
    global source
    assert source.count(a)==1,(a,source.count(a))
    source=source.replace(a,b)
@contextmanager
def edit(name):
    global source
    p=out/name
    source=p.read_text()
    yield
    p.write_text(source)

with edit('kernel.hpp'):
    swap('struct Recorder{','#include "service.hpp"\nstruct Recorder{')
    swap('struct State{','struct State{\n    array<Service8,M> quota;')
    swap('end=t+net.cpu(b.mc,v)','end=s.quota[v].peek(t,net.cpu(b.mc,v))')
    swap('t1=t0+net.cpu(b.mc,v)','t1=s.quota[v].peek(t0,net.cpu(b.mc,v))')
    swap('item.ready[w]=max(t,s.cpu[w])+net.cpu(b.mc,w);',
         'item.ready[w]=s.quota[w].peek(max(t,s.cpu[w]),net.cpu(b.mc,w));')
    swap('s.cpu[lane.v]=lane.end;', '''s.cpu[lane.v]=s.quota[lane.v].run(lane.start,net.cpu(b.mc,lane.v),b.mc);
        assert(s.cpu[lane.v]==lane.end);''')

with edit('engine8.hpp'):
    swap('i64 end=max(t,w.st.cpu[d])+net.cpu(25,d);',
         'i64 end=w.st.quota[d].peek(max(t,w.st.cpu[d]),net.cpu(25,d));')
    swap('w.st.cpu[d]=max(w.st.cpu[d],t)+net.cpu(25,d);',
         'w.st.cpu[d]=w.st.quota[d].run(max(w.st.cpu[d],t),net.cpu(25,d),25);')
    swap('i64 local=max(w.st.cpu[d],t)+net.cpu(b.mc,d);',
         'i64 local=w.st.quota[d].peek(max(w.st.cpu[d],t),net.cpu(b.mc,d));')
with edit('common.hpp'):
    swap('struct Common{','struct Common{\n    array<Service8,10> quota;')
    swap('cpu[v]=max(cpu[v],t)+net.cpu(mc,v);','cpu[v]=quota[v].run(max(cpu[v],t),net.cpu(mc,v),mc);')
with edit('zhu7.hpp'):
    swap('if(!charge(v,x.kb,t))continue;', '''assert(start/SPAN==(edge-1)/SPAN);
            if(edge-start>quota[v].left(start))continue;
            if(!charge(v,x.kb,t))continue;''')
    swap('auto trial=cpu;for(auto &x:trial)x=max(start,x);', '''auto trial=cpu;auto calendar=quota;
            for(int v=0;v<10;v++)trial[v]=calendar[v].available(max(start,trial[v]));''')
    swap('trial[u]+=net.cpu(b.mc,u);last=max(last,trial[u]);','''auto end=calendar[u].run(trial[u],net.cpu(b.mc,u),b.mc);
                trial[u]=calendar[u].available(end);last=max(last,end);''')
    swap('auto load=max(cpu[u],ready);','auto load=quota[u].available(max(cpu[u],ready));')
    swap('if(load<max(cpu[least],ready))','if(load<quota[least].available(max(cpu[least],ready)))')
    swap('load>max(cpu[m],ready))&&load+net.cpu(b.mc,u)<=horizon',
         'load>quota[m].available(max(cpu[m],ready)))&&quota[u].peek(load,net.cpu(b.mc,u))<=horizon')
with edit('bench8.cpp'):
    # Only the five community-controller variants and Zhu_early are enabled.
    a=source.index('#include "amadeo8.hpp"')
    b=source.index('#include "zhu7.hpp"')
    source=source[:a]+source[b:]
    a=source.index('#ifdef HAVE_DG')
    b=source.index('if(name=="zhu"')
    source=source[:a]+source[b:]
    a=source.index('if constexpr(is_same_v<Controller,Amadeo8>)')
    b=source.index('#endif',a)
    source=source[:a]+source[b:]
    swap('void paper(Common &a){','''template<class C>void audit(const C& c,Metrics m,const string& name){
        static_assert(FRAME8==SPAN);
        ofstream f(root+"/ledger_"+name+".csv");
        f<<"site,service_us,wait_us,stalls,calls,mc,mhz";
        for(int i=0;i<Service8::depth;i++)f<<",f"<<i;
        f<<"\\n";
        i64 sum=0;
        for(int v=0;v<N8;v++){
            auto &z=c.quota[v];sum+=z.verify(net.mhz[v],c.cpu[v]);
            f<<v<<","<<z.busy<<","<<z.idle<<","<<z.stalls<<","<<z.calls<<","<<z.mc<<","<<net.mhz[v];
            for(int x:z.by)f<<","<<x;
            f<<"\\n";
        }
        f.close();assert(f);
        assert(sum==m.base_mc+m.extra_mc+m.pre_mc+25*m.queries);
    }
    void paper(Common &a){''')
    swap('paper(a);logrow','audit(a,a.stats,name);paper(a);logrow')
    swap('logrow(bit,name,m,finish,us);','audit(s,m,name);logrow(bit,name,m,finish,us);')
    swap('string dest=argv[1];','''check8();
    credit8=FRAME8*stoi(getenv("CREDIT_PCT"))/100;
    assert(credit8>0 && credit8<=FRAME8 && stoi(argv[7])==100 && stoi(argv[12])==0);
    string dest=argv[1];''')

compiler=os.getenv('CXX','g++')
cmd=[compiler,'-std=c++17','-O3','-DN8=10','-I_private','_private/bench8.cpp','-o','_private/quota8']
subprocess.run(cmd,check=True)
inputs={str(p):digest(p) for p in paths+[Path('build.py'),Path('run.py')]}
(out/'audit.json').write_text(json.dumps(dict(inputs=inputs,cmd=cmd,binary=digest(out/'quota8'),
    version=subprocess.check_output([compiler,'--version'],text=True).splitlines()[0]),indent=2)+'\n')
