"""Long single-trace endurance check on Linux. No fitting or seed-level inference."""
import subprocess,sys,shutil
from pathlib import Path
d=Path('tmp/soak')
d.mkdir(exist_ok=True,parents=True)
def swap(x,a,b):
    assert x.count(a)==1,a
    return x.replace(a,b)
s=Path('stream.cpp').read_text()
s=swap(s,'{{20000,32},{20000,120},{30000,32},{30000,120}}','{{20000,32}}')
s=swap(s,'{"direct","none","port","group","adaptive"}','{"direct","quick","adaptive"}')
s=swap(s,'for(bool g:{false,true})','for(bool g:{true})')
s=swap(s,'RNG order(582902);','RNG order(91733);')
s=swap(s,'assert(t<15000000);','assert(t<120000000);')
# Stop revisiting drained batches. Drop the references held by the trace only.
s=swap(s,'void receive(int submitted){','int retired=0; void receive(int submitted){')
s=swap(s,'for(int i=0;i<submitted;i++){','for(int i=retired;i<submitted;i++){')
s=swap(s,'write_ns+=ns()-a;', '''while(retired<submitted){
            auto& b=f[retired]; if(b.planned<0)break;
            bool done=true;
            for(int j=0;j<J;j++)if(!b.reject[j]&&!b.done[j])done=false;
            if(!done)break;
            for(int j=0;j<J;j++)for(int m=0;m<H;m++){
                b.answer[j][m].reset(); b.query[j][m].reset();
            }
            ++retired;
        }
        write_ns+=ns()-a;''')
(d/'soak.cpp').write_text(s)
shutil.copyfile('../bin/second/policy.hpp',d/'policy.hpp')
a=Path('analyze.py').read_text()
for x,y in [('default=30781','default=31439'),('default=20)','default=1)'),('steps=[20000,30000]','steps=[20000]'),('rates=[32,120]','rates=[32]'),("arms=['adaptive','direct','group','none','port']","arms=['adaptive','direct','quick']"),('batch=20','batch=3000'),('gate=[0,1]','gate=[1]'),('nunique().eq(10).all() and a.order.between(0,9)','nunique().eq(3).all() and a.order.between(0,2)')]:
    a=swap(a,x,y)
a=a[:a.index("u['on_pct']")]+"""u['on_pct']=100*u.on_time/n
u['reject_pct']=100*u.reject/n
u['late_pct']=100*(u.accepted-u.on_time)/n
u['cpu_ms']=(u.pack_ns+u.query_ns)/(1e6*n)
assert u.wall_us.between(59980000,120000000).all() and len(u)==3
save(u,'summary')
b['window_s']=b.batch//250*5
w=b.groupby(['arm','window_s'],as_index=False)[['on_pct','reject_pct','lag_us','plan_us','hits_pct']].mean()
save(w,'windows')
print(u[['arm','on_pct','reject_pct','late_pct','plan_us','wall_us','checked']].to_string(index=False))
"""
(d/'check.py').write_text(a)
r=Path('run.sh').read_text()
for x,y in [('cd "$(dirname "$0")"','cd "$(dirname "$0")/../.."'),('-I../src stream.cpp -o tmp/stream','-I../src -I. tmp/soak/soak.cpp -o tmp/soak/program'),('tmp/stream tmp/corpus','tmp/soak/program tmp/corpus'),('run.sh >','run.sh analyze.py soak.py tmp/soak/{soak.cpp,policy.hpp,run.sh,check.py} >')]:
    r=swap(r,x,y)
(d/'run.sh').write_text(r)
out=Path(sys.argv[2] if len(sys.argv)>2 else 'soak')
if sys.argv[1]=='run':
    subprocess.run(['bash',d/'run.sh',out,'31439','1','3000'],check=True)
else:
    assert sys.argv[1]=='verify'
    subprocess.run("gzip -cd ../../v7/results/{Main,Budget,Transfer}_scores.csv.gz > tmp/soak/corpus",shell=True,executable='/bin/bash',check=True)
    data=(out/'inputs.sha256').read_text().replace('  tmp/corpus','  tmp/soak/corpus')
    subprocess.run(['sha256sum','-c','-'],text=True,input=data,check=True)
before={f:f.read_bytes() for f in (out/'summary.csv',out/'windows.csv') if f.exists()}
subprocess.run([sys.executable,'-B',d/'check.py',out],check=True)
if sys.argv[1]=='verify':
    assert len(before)==2 and all(f.read_bytes()==data for f,data in before.items())

