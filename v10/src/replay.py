"""Regenerate deterministic scores, including job-by-job fingerprints."""
import gzip,csv
from run import run,arms
with gzip.open('results/sim.csv.gz','rt') as f:
    db={(int(x['seed']),int(x['bw']),int(x['rate']),x['arm']):x for x in csv.DictReader(f)}
for s,b,r in [(42000,10,-4),(42003,25,0),(42002,100,6),(42029,10,2)]:
    for x in run((s,b,r)):
        old=db[s,b,r,x['arm']]
        for k in old:
            if k not in ('d50','d99','late','plan_ns'):
                assert old[k]==str(x[k]),(s,b,r,x['arm'],k,old[k],x[k])
print('PASS',4*len(arms),'simulated streams including job status hashes')
