"""Post-primary experiment, new independent seeds. Build without changing policy.hpp or bin/bench."""
from pathlib import Path
import json,sys,subprocess,csv,random,io,gzip,os,time,hashlib
from concurrent.futures import ThreadPoolExecutor
D=Path('bin/second')
def build():
    D.mkdir(parents=True,exist_ok=True)
    p=Path('bin/policy.hpp').read_text()
    hook='Plan best=once(0,0);'
    assert p.count(hook)==1
    p=p.replace(hook,"""
        if(mode=="quick"||mode=="cascade"||mode=="pair"||mode=="localfit"||mode=="rich"){
            Plan b=once(1,0);
            auto attempt=[&](int k,int opt){
                if(b.good==n)return;
                Plan trial=once(k,opt);
                if(rank(trial)<rank(b))b=std::move(trial);
            };
            // Identical first order for all. Stop on full rescue.
            if(mode!="quick"&&b.good<n){
                branches=1;
                attempt(4,4);attempt(1,5);
            }
            if(mode!="pair"){
                attempt(0,0);attempt(2,0);attempt(3,0);
            }
            if((mode=="cascade"||mode=="rich")&&b.good<n){
                bool shared=b.latewait>0;
                for(auto&x:freq)if(x.second>=2&&n-b.good>=2){shared=true;break;}
                if(shared){groups=1;attempt(1,2);attempt(4,2);}
                if(b.good<n&&n>=3&&b.failConflict){
                    auto o=b.order;
                    int k=*std::min_element(b.rejected.begin(),b.rejected.end(),[&](int i,int j){return remaining[i]<remaining[j];});
                    auto pos=std::find(o.begin(),o.end(),k);std::rotate(o.begin(),pos,pos+1);
                    ++calls;auto trial=run(o,4);
                    if(rank(trial)<rank(b))b=std::move(trial);
                }
                if(mode=="rich"){
                    attempt(3,4);attempt(7,4);attempt(4,5);attempt(2,5);
                }
            }
            b.trials=calls;b.branches=branches;b.groupCalls=groups;
            return b;
        }
        """+hook)
    (D/'policy.hpp').write_text(p)
    (D/'bench.cpp').write_bytes(Path('src/bench.cpp').read_bytes())
    subprocess.run(['g++','-std=c++17','-O3','-Wall','-Isrc',str(D/'bench.cpp'),'-o',str(D/'bench')],check=True)
def one(j):
    seed,bw,load=j
    while Path('runs/pause').exists():time.sleep(2)
    args='direct quick cascade pair localfit rich adaptive joint fit2'.split()
    random.Random(345*seed+bw+load).shuffle(args)
    f=subprocess.run([str(D/'bench'),str(seed),str(bw),str(load),'60','50','0','16','0',*args],capture_output=True,text=True,check=True)
    z=list(csv.DictReader(io.StringIO(f.stdout)))
    assert len(z)==len(args) and len({x['hash'] for x in z})==1
    for x in z:
        a=x.pop('flags')
        assert a.count('1')==int(x['good']) and a.count('x')==int(x['rejected']) and '0' not in a
        x['check']=hashlib.sha256(a.encode()).hexdigest()[:16]
    return z
if __name__=='__main__':
    build()
    tasks=[(s,b,l) for s in range(36500,36530) for b in [10,25,100] for l in [2,6,0,-4]]
    with ThreadPoolExecutor(int(os.environ.get("JOBS","4"))) as pool:
        rows=[]
        for i,z in enumerate(pool.map(one,tasks)):
            rows.extend(z)
            if i%60==59:print(i+1,time.ctime())
    with gzip.open('results/second.csv.gz','wt',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(rows)
    Path('results/second.json').write_text(json.dumps({f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in [
        'src/second.py','bin/policy.hpp','bin/second/policy.hpp','src/bench.cpp','results/second.csv.gz']},indent=2)+'\n')
