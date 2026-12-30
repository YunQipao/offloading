"""Check expiry semantics and compare the enhanced endpoints with v10."""
from pathlib import Path
import csv,io,subprocess
def run(cmd,**kwargs):
    return subprocess.run(cmd.split(),check=True,**kwargs)
run('python3 -B src/build.py')
run('python3 -B src/build.py',cwd='../v10')
run('g++ -std=c++17 -O2 -Ibin/sim -I../v9/src src/check.cpp -o bin/check')
run('bin/check')
legacy=['adaptive','direct','edf','he','zhu','amadeo','hecache','zhucache']
new=[k+'_all' if k in ('amadeo','hecache','zhucache') else k for k in legacy]
def parse(prefix,params,arms):
    d=subprocess.check_output([prefix+'bin/sim/bench',*params.split(),*arms],text=True)
    return list(csv.DictReader(io.StringIO(d)))
n=0
for r in (2,6,0,-4):
    for b in (10,25,100):
        args=f'51200 {b} {r} 60 50 0 16 0'
        a=parse('../v10/',args,legacy)
        z=parse('',args,new)
        for x,y in zip(a,z):
            for k in x:
                if k not in ['arm','plan_ns','d50','d99','late']:
                    assert x[k]==y[k],(args,x['arm'],k)
            n+=1
print('Matched v10 outcomes and counters:',n)
