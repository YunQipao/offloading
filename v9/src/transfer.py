"""Separate deployment diagnostic: hold all joint constraints fixed. Run after training."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,json,io,csv,hashlib,gzip,os,random
D=Path('bin/transfer')
D.mkdir(exist_ok=True,parents=True)
base=Path('../v8/src')
policy=Path('src/policy.hpp').read_text()
nn=(base/'dgma8.hpp').read_text().split('struct DGMA8')[0].replace('#include "common.hpp"','#include <vector>\n#include <string>\n#include <cstddef>')
p=policy.replace('namespace top9 {',nn+'\nnamespace top9 {')
mark='    int n;\n    Planner'
assert p.count(mark)==1
p=p.replace(mark,'''    vector<std::array<float,110>> action;
    void actors(){
        if(mode!="old"&&mode!="new")return;
        static dgma::Network old("../v8/src/dgma/actor.bin");
        static dgma::Network fresh("dgma/models/actor.bin");
        action.resize(n);assert(cfg.n==10);
        double hz[10],busy[10];
        for(int d=0;d<10;d++){
            hz[d]=5000000./cfg.ratio[d];
            busy[d]=(original.res[3*d].tail(now)-now)*1e-6;
        }
        for(int i=0;i<n;i++){
            const Job&j=jobs[i];
            dgma::Request r;
            r.n=int(j.blocks.size());r.due=(j.due-now)*1e-6;
            int d=j.dst;
            for(int k=0;k<r.n;k++){
                r.mc[k]=j.blocks[k].cpu/200.;r.kb[k]=j.blocks[k].out_bytes/1000.;
            }
            float obs[dgma::D];
            double ingress=(original.res[3*d+1].tail(now)-now)*1e-6;
            r.observation(obs,d,hz,busy,ingress,cfg.prop*1e-6,cfg.mbps,false);
            (mode=="old"?old:fresh).forward(d,obs,action[i].data());
        }
    }
'''+mark)
p=p.replace('original.expire(t);works','original.expire(t);actors();works')
# Isolate the effect of continuous learned scores on feasible NEW executions.
p=p.replace('x.value=x.end;', '''x.value=x.end;
            if(!action.empty() && x.end<=j.due && !live && !b.mask)
                x.value-=Time(60000.*(1.+action[ji][bi*10+(v-d+10)%10]));''')
(D/'policy.hpp').write_text(p)
(D/'bench.cpp').write_bytes(Path('src/bench.cpp').read_bytes())
subprocess.run(['g++','-std=c++17','-O3','-Isrc','-I../v8/src',str(D/'bench.cpp'),'-o',str(D/'bench')],check=True)
def one(args):
    seed,bw,rate=args
    modes=['direct','old','new','adaptive']
    random.Random(117*seed+bw+rate).shuffle(modes)
    cmd=[str(D/'bench'),str(seed),str(bw),str(rate),'60','50','0','10','0',*modes]
    a=subprocess.check_output(cmd,text=True)
    rows=list(csv.DictReader(io.StringIO(a)))
    assert len(rows)==4 and len({r['hash'] for r in rows})==1
    for row in rows:
        f=row.pop('flags')
        assert f.count('1')==int(row['good']) and '0' not in f
        row['check']=hashlib.sha256(f.encode()).hexdigest()[:16]
    return rows
cases=[(seed,bw,rate) for seed in range(36600,36620) for bw in (10,100) for rate in (6,-4)]
with ThreadPoolExecutor(3) as pool:
    rows=[r for a in pool.map(one,cases) for r in a]
with gzip.open('results/transfer.csv.gz','wt',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
    w.writeheader();w.writerows(rows)
files=['../v8/src/dgma/actor.bin','dgma/models/actor.bin','src/transfer.py','bin/transfer/policy.hpp','src/bench.cpp','results/transfer.csv.gz']
Path('results/transfer.json').write_text(json.dumps({n:hashlib.sha256(Path(n).read_bytes()).hexdigest() for n in files},indent=2)+'\n')
print('Transfer rows',len(rows))
