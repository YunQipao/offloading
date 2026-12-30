"""Post-hoc tests on the original matched cases. Retain existing simulation outputs."""
import run
from pathlib import Path
import subprocess
p=Path('bin/sim/policy.hpp')
s=p.read_text()
def sub(a,b):
    global s
    assert s.count(a)==1
    s=s.replace(a,b)
sub('if(best.end<=j.due && !(opt==2&&freq.at(b.key)>=2&&best.site!=d))return best;',
    '''if(best.end<=j.due && F.option!="eager" && (F.option=="rescue"||!(opt==2&&freq.at(b.key)>=2&&best.site!=d)))return best;''')
sub('if(gate&&end>j.due){','if(gate&&end>j.due-(F.option=="reserve"?max(0LL,j.due-now)/10:0)){')
sub('F.option!="fallback"','F.option!="fallback"&&F.option!="eft"')
p.write_text(s)
q=Path('bin/sim/bench.cpp')
b=q.read_text()
assert b.count('F.option!="onlyreuse"')==1
q.write_text(b)
subprocess.run('g++ -O3 -std=c++17 -Wall -I../v9/src bin/sim/bench.cpp -o bin/sim/bench'.split(),check=True)
run.arms='adaptive adaptive_eager adaptive_rescue adaptive_reserve hecache_eft zhucache_eft amadeo_eft hecache_native zhucache_native amadeo_native'.split()
exec(Path('src/run.py').read_text().split("if __name__=='__main__':")[1].replace('results/sim.csv.gz','results/extra.csv.gz').replace('\n    ','\n'),vars(run))
