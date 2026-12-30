"""Build the real v10 ten-worker test with one-factor removals of AR."""
from pathlib import Path
import subprocess,json
p=Path('bin')
p.mkdir(exist_ok=True)
import sys
tag='verify' if 'verify' in sys.argv else 'live'
spec=json.loads(Path('protocol.json').read_text())[tag]
def swap(s,x,y):
    assert s.count(x)==1,x
    return s.replace(x,y)
def load(s):return Path(s).read_text()
build=load('../v10/live/build.py').split('subprocess.run(')[0]
exec(swap(build,"Path('src/guard.inc')","Path('../v10/src/guard.inc')"),{})
h=load(p/'policy.hpp')
h=swap(h,'struct Planner{','inline std::string feature;\nstruct Planner{')
h=swap(h,'mode!="none"&&mode!="edf0"','feature!="nocopy"&&mode!="none"&&mode!="edf0"')
h=swap(h,'&&urgent&&contested','&&urgent&&contested&&feature!="nogroup"')
h=swap(h,'Plan best=once(0,0);','''if(mode=="greedy"){Plan b=once(0,0);b.trials=1;return b;}
        Plan best=once(0,0);''')
(p/'policy.hpp').write_text(h)
pred=load('../v10/live/predict.hpp')
pred=swap(pred,'int mode=0;','int mode=0;array<double,31> rolling{};')
pred=swap(pred,'if(mode==0)','''if(mode==4){
            if(!n)return 1.;
            auto a=rolling;int m=min(31LL,n);
            nth_element(a.begin(),a.begin()+m/2,a.begin()+m);
            return a[m/2];
        }
        if(mode==0)''')
pred=swap(pred,'station[v]=clamp','rolling[(n-1)%31]=ratio;\n        station[v]=clamp')
(p/'predict.hpp').write_text(pred)
m=load(p/'machine.hpp')
m=swap(m,'int load=0;','T queued=0;int load=0;')
m=swap(m,'return out;', '(kind==FILL?bg:ops).back().queued=now();return out;')
(p/'machine.hpp').write_text(m)
s=load(p/'live.cpp')
s=swap(s,'est.mode=arm=="cold"', 'top9::feature=arm;est.mode=arm=="median"?4:arm=="cold"')
s=swap(s,'store[d].freq[k]++;','''store[d].freq[k]++;
            if(arm!="fifo"){
                auto fresh=prev(ops.end());T cutoff=now()-20000;
                auto pos=find_if(ops.begin(),fresh,[&](auto& op){
                    return op.kind==PACK&&!op.active&&op.u==d&&(arm!="cap"||op.queued>cutoff);
                });
                if(pos!=fresh)ops.splice(pos,ops,fresh);
            }''')
a=s.index('string name=arm');b=s.index('auto p=top9::choose',a)
s=s[:a]+'''string name=arm=="edf"||arm=="greedy"||arm=="direct"?arm:arm=="simple"?"direct":"adaptive";
        '''+s[b:]
s=s[:s.index('    for(string a:')]+'''    for(string a:{'''+','.join(json.dumps(x) for x in spec['arms'].split())+'''})menu.emplace_back(a,true);
'''+s[s.index('    T base=ns();'):]
s=swap(s,'order(726310)','order(517309)' if tag=='live' else 'order(518309)')
if tag=='verify':s=swap(s,'arm=="cold"?0:', '(arm=="cold"||arm=="simple")?0:')
(p/'live.cpp').write_text(s)
subprocess.run('g++ -O3 -Wall -std=c++17 -I../v9/src -I../v9/live bin/live.cpp -o bin/runtime -lbz2 -lz'.split(),check=True)
if __name__=='__main__' and 'run' in __import__('sys').argv:
    d=Path('results')/tag;d.mkdir(parents=True)
    with open('bin/corpus','wb') as f:
        subprocess.run(['gzip','-cd',*['../v7/results/'+n+'_scores.csv.gz' for n in ['Main','Budget','Transfer']]],stdout=f,check=True)
    with open(d/'clock','w') as log:
        def mark():
            subprocess.run(['date','-u'],stdout=log,check=True)
            subprocess.run(['cat','/sys/fs/cgroup/cpu.stat'],stdout=log,check=True)
        mark()
        subprocess.run(['bin/runtime','bin/corpus',str(spec['start']),str(spec['seeds']),str(d),str(spec['batches'])],check=True)
        mark()
