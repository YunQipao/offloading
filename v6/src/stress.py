"""Last prespecified stress check after Confirm. No feedback into earlier panels."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,os,subprocess
from build6 import swap
from confirm import build as previous

spec=json.loads(Path('stress.json').read_text())

def build():
    if not Path('bin/confirm.cpp').exists(): previous()
    base=Path('bin/confirm.cpp')
    assert hashlib.sha256(base.read_bytes()).hexdigest()==spec['input_sha256']
    s=base.read_text()
    a,b=s.index('const vector<Choice> designs='),s.index('vector<Config> configs()')
    s=s[:a]+'''const vector<Choice> designs={
    {"off","off"},{"joint","dual"},{"switch","dual"},{"pace","dual"},
    {"budget","dual"},{"pc_dual","dual"},{"pc_fast","fast"},{"pc_fixed","fixed"},{"pc_lru","lru"}
};
'''+s[b:]
    s=s.replace('arm.label=="switch_budget"','arm.label.rfind("pc_",0)==0')
    s=swap(s,'arm.label!="switch_budget"','arm.label.rfind("pc_",0)!=0')
    s=swap(s,'        if(smart)check_batch=together;', '''        bool paced=arm.label=="pace"||arm.label.rfind("pc_",0)==0;
        if(paced){
            // Compare one representative transfer with recomputation, and
            // bound the queued work that can justify holding a whole batch.
            i64 cost=0,remote=0,debt=0;
            for(const auto& x:jobs){
                cost+=net.cpu(400,x.dst);
                remote+=net.prop[x.dst]+net.wire(200);
            }
            for(int d=0;d<net.nodes;d++)
                debt=max(debt,max(w.st.cpu[d],lane(d))-t);
            together=(together||remote<=cost)&&debt*i64(jobs.size())<=local;
            smart=true;
        }
        if(smart)check_batch=together;''')
    s=swap(s,'bool batch=env=="j_batch";','bool batch=env=="j_batch"; RNG jitter(3449+seed);')
    s=swap(s,'            int size=20;','''            // Independent jitter of 1..10 slots. Offsets in first half
            // of each slot guarantee >40ms gaps even across window edges.
            if(env=="j_jitter")pieces=ui(jitter,1,10);
            vector<i64> times(pieces);
            for(int u=0;u<pieces;u++){
                times[u]=index*2*SECOND+u*(2*SECOND/pieces);
                if(env=="j_jitter")times[u]+=ui(jitter,0,SECOND/pieces);
            }
            int size=20;''')
    s=swap(s,'x.at=index*2*SECOND+part*(2*SECOND/pieces);','x.at=times[part];')
    s=swap(s,'{5,10,15,25,50,100}', '{5,10,25,100}')
    s=swap(s,'"j_stream","j_batch","j_mix"', '"j_stream","j_batch","j_mix","j_jitter"')
    Path('bin/stress.cpp').write_text(s)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc','-I../v5/src','bin/stress.cpp','-o','bin/stress'],check=True)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    build()
    root=Path('runs/Stress')
    (root/'private').mkdir(parents=True,exist_ok=False)
    seeds=list(range(*spec['range']))
    def task(seed):
        with (root/'private'/f'{seed}.log').open('w') as log:
            subprocess.run(['bin/stress',str(seed),str(root)],check=True,stdout=log,stderr=subprocess.STDOUT)
        print('Stress',seed,flush=True)
    inputs=['stress.json','src/stress.py','bin/confirm.cpp','bin/stress.cpp','bin/stress']
    def digests():return {f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in inputs}
    src=digests()
    with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(task,seeds))
    assert digests()==src
    (root/'complete.json').write_text(json.dumps(dict(panel='Stress',seeds=seeds,sha256=src,jobs=6),indent=2)+'\n')
