"""Post-primary timing ablation. Use the already generated live build."""
from pathlib import Path
import subprocess
p=Path('bin/live.cpp').read_text()
def swap(a,b):
    global p
    assert p.count(a)==1,a
    p=p.replace(a,b)
swap('{"cold","fixed","pooled","direct","ar","guard","bounded","budget"}','{"direct","cold","fixed","bounded","one","six","elastic"}')
swap('RNG order(726310);','RNG order(101760);')
swap('T at=0,issued','T deadline=40000;T at=0,issued')
swap('b.issued=now();','''b.issued=now();
        b.deadline=arm=="direct"?40000:arm=="one"?1000:arm=="six"?6000:3000;
        if(arm=="elastic"){
            // Fit the wait to the earliest slack, discounting current load.
            T slack=1000000;
            for(auto& j:b.jobs){
                T work=0;
                for(auto &k:j.blocks)work+=k.cpu;
                slack=min(slack,j.due-b.at-T(est.factor(j.dst,est.executing+1)*work/2));
            }
            b.deadline=clamp(slack/(4+est.executing),800LL,5000LL);
        }''')
swap('if((arm=="bounded"||arm=="budget")&&t>=b.at+3000)','if(t>=b.at+b.deadline)')
swap('f[j].at+((arm=="bounded"||arm=="budget")?3000:wait_us)','f[j].at+f[j].deadline')
swap('reject,on_time";','reject,on_time,wait_limit";')
swap("<<dropped<<','<<on;","<<dropped<<','<<on<<','<<b.deadline;")
Path('bin/sweep.cpp').write_text(p)
subprocess.run('g++ -O3 -std=c++17 -I../v9/src -I../v9/live -Ilive bin/sweep.cpp -o bin/sweep -lbz2 -lz'.split(),check=True)
d=Path('results/sweep')
d.mkdir()
subprocess.run('bin/sweep bin/corpus 41600 12 results/sweep 20'.split(),check=True)
