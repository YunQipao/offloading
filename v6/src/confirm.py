"""Freeze the arrival-aware switching rule, then evaluate fresh streams."""
import hashlib,json,subprocess,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from build6 import swap
from extend import make

def build():
    make()
    s=Path('bin/extended.cpp').read_text()
    a,b=s.index('const vector<Choice> designs='),s.index('vector<Config> configs()')
    s=s[:a]+'''const vector<Choice> designs={
  {"off","off"},{"joint","dual"},{"gate","dual"},{"budget","dual"},
  {"switch","dual"},{"switch_fast","fast"},{"switch_fixed","fixed"},{"switch_budget","dual"}
};
'''+s[b:]
    s=s.replace('"gate_budget"','"switch_budget"')
    s=swap(s,'i64 step_hint=0;', 'i64 last_seen=-1,step_hint=0; long long synced=0; std::set<i64> omit;')
    s=swap(s,'        bool sync=check_batch||arm.label=="sync";','''        bool smart=arm.label.rfind("switch",0)==0;
        i64 local=0;
        for(const auto& x:jobs)local+=net.cpu(x.mc,x.dst);
        // At least one job per worker and a gap sufficient to do the
        // average job alone. No input category or scenario name is used.
        bool together=jobs.size()>=size_t(net.nodes) &&
                      (last_seen<0 || (t-last_seen)*i64(jobs.size())>=local);
        if(smart)check_batch=together;
        bool sync=check_batch;
        if(sync)synced+=jobs.size();
        last_seen=t;''')
    s=swap(s,'if(bypass_now)bypass+=jobs.size();','''if(bypass_now){
                bypass+=jobs.size();
                if(smart)omit.insert(t);
            }''')
    s=swap(s,'    void finish(const Job& j){','''    void finish(const Job& j){
        // When a whole batch bypasses the directory it also avoids fills.
        if(omit.count(j.at))return;''')
    s=swap(s,'bypass,preview_tests\\n','bypass,preview_tests,synced\\n')
    s=swap(s,'<<e.preview_tests<<"\\n";','<<e.preview_tests<<","<<e.synced<<"\\n";')
    s=swap(s,'int pieces=batch?1:10;', '''int pieces=batch?1:10;
            if(env=="j_mix"){
                constexpr int splits[]={1,2,4,10};
                pieces=splits[(h+2+w)%4];
            }''')
    s=swap(s,'{5,10,25,100}', '{5,10,15,25,50,100}')
    s=swap(s,'"j_stream","j_batch"', '"j_stream","j_batch","j_mix"')
    Path('bin/confirm.cpp').write_text(s)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc','-I../v5/src','bin/confirm.cpp','-o','bin/confirm'],check=True)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    build()
    root=Path('runs/Confirm')
    (root/'private').mkdir(parents=True,exist_ok=False)
    seeds=list(range(9400,9430))
    def task(seed):
        with (root/'private'/f'{seed}.log').open('w') as log:
            subprocess.run(['bin/confirm',str(seed),str(root)],check=True,stdout=log,stderr=subprocess.STDOUT)
        print('Confirm',seed,flush=True)
    inputs=['src/confirm.py','src/extend.py','src/engine.hpp','src/adaptive.hpp','src/joint.cpp','bin/confirm.cpp','bin/confirm']
    def digests():return {f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in inputs}
    src=digests()
    with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(task,seeds))
    assert digests()==src
    (root/'complete.json').write_text(json.dumps(dict(panel='Confirm',seeds=seeds,sha256=src,jobs=6),indent=2)+'\n')
