"""Exploratory follow-up on fresh seeds. Compile using frozen v6 headers."""
import hashlib,os,subprocess,json,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from build6 import swap

def make():
    s=Path('src/engine.hpp').read_text()
    start=s.index('const vector<Choice> designs=')
    end=s.index('vector<Config> configs()')
    s=s[:start]+'''const vector<Choice> designs={
   {"off","off"},{"joint","dual"},{"lru","lru"},{"fast","fast"},{"fixed","fixed"},
   {"sync","dual"},{"gate","dual"},{"gate_fixed","fixed"},{"gate_fast","fast"},
   {"gate_lru","lru"},{"budget","dual"},{"gate_budget","dual"}
};
'''+s[end:]
    s=s.replace('arm.label=="budget"','(arm.label=="budget"||arm.label=="gate_budget")')
    s=s.replace('e.(arm.label=="budget"||arm.label=="gate_budget")','(e.arm.label=="budget"||e.arm.label=="gate_budget")')
    s=swap(s,'arm.label!="budget"','(arm.label!="budget"&&arm.label!="gate_budget")')
    s=swap(s,'    void submit(const Jobs& jobs,i64 t,bool measured,size_t offset){',
      '''    long long bypass=0,preview_tests=0;
    void submit(const Jobs& jobs,i64 t,bool measured,size_t offset){
        bool check_batch=arm.label.rfind("gate",0)==0;
        bool sync=check_batch||arm.label=="sync";
        bool bypass_now=false;
        std::vector<Pending> admissions;
        i64 barrier=t;''')
    s=swap(s, '        for(int j=0;j<int(jobs.size());j++){', '''        if(check_batch){
            // Blind dry-run: no cache masks, no future arrivals and no
            // mutations to the real controller. Account for preview runtime.
            Online<10> shadow=w;
            Jobs pilot=jobs;
            for(auto& j:pilot)for(int b=0;b<j.n;b++)j.b[b].cached=0;
            auto r=shadow.run(pilot,t,step_hint,true);
            preview_tests+=r.tries;
            bypass_now=(r.score.on==i64(jobs.size()));
            if(bypass_now)bypass+=jobs.size();
        }
        for(int j=0;j<int(jobs.size());j++){''')
    s=swap(s,'    long long bypass=0','    i64 step_hint=0; long long bypass=0')
    s=swap(s,'if(!ask(e.job,b,t))continue;', 'if(bypass_now||!ask(e.job,b,t))continue;')
    s=swap(s,'''            waiting.push(e);
        }
        overhead''','''            barrier=max(barrier,e.ready);admissions.push_back(e);
        }
        for(auto& e:admissions){
            if(sync)e.ready=barrier;
            assert(e.ready<=t+40000);
            waiting.push(e);
        }
        overhead''')
    s=swap(s,'e.submit(jobs,t,measure,offset);','e.step_hint=step;e.submit(jobs,t,measure,offset);')
    s=swap(s,'max_end_us\\n','max_end_us,bypass,preview_tests\\n')
    s=swap(s,'<<last<<"\\n";','<<last<<","<<e.bypass<<","<<e.preview_tests<<"\\n";')
    path=Path('bin/extended.cpp')
    path.write_text(s.replace('#pragma once','')+'\n'+Path('src/joint.cpp').read_text().replace('#include "engine.hpp"',''))
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc','-I../v5/src',str(path),'-o','bin/extended'],check=True)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    make()
    dest=Path('runs/Extra')
    (dest/'private').mkdir(parents=True,exist_ok=False)
    seeds=list(range(9300,9330))
    def run(seed):
        with (dest/'private'/f'{seed}.log').open('w') as log:
            subprocess.run(['bin/extended',str(seed),str(dest)],check=True,stdout=log,stderr=subprocess.STDOUT)
        print('Extra',seed,flush=True)
    inputs=['src/extend.py','src/engine.hpp','src/joint.cpp','src/adaptive.hpp','bin/extended','bin/extended.cpp']
    def hashes():return {f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in inputs}
    code=hashes()
    with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(run,seeds))
    assert code==hashes()
    (dest/'complete.json').write_text(json.dumps(dict(panel='Extra',seeds=seeds,sha256=code,jobs=6),indent=2)+'\n')
