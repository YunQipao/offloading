"""Run the prespecified cache and guard panels in order. Starts only new run directories."""
from concurrent.futures import ThreadPoolExecutor
import argparse, hashlib, json, subprocess, time
from pathlib import Path

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def stage(spec,jobs):
    name=spec['stage']
    prog=spec['binary']
    seeds=[x for a,b in spec['seeds'] for x in range(a,b)]
    root=Path('runs',name)
    (root/'private').mkdir(exist_ok=False,parents=True)
    files=['src/launch.py','protocol.json','src/build.py','src/replay.hpp','src/guard.hpp','src/'+prog+'.cpp','bin/'+prog]
    if prog=='cache': files+=['src/pricing.hpp']
    if prog=='guard': files+=['data/days.csv','data/new.csv','data/third.csv']
    files+=list(Path('bin/include').iterdir())
    sources={str(f):sha(f) for f in files}
    started=time.time()
    def one(seed):
        with (root/'private'/f'{seed}.log').open('w') as log:
            subprocess.run(['bin/'+prog,str(seed),str(root)],check=True,stdout=log,stderr=subprocess.STDOUT)
        print(name,seed,round(time.time()-started,1),flush=True)
        return seed
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        assert list(pool.map(one,seeds))==seeds
    assert all(sha(p)==h for p,h in sources.items())
    elapsed=round(time.time()-started,3)
    (root/'complete.json').write_text(json.dumps(dict(stage=name,seeds=seeds,seconds=elapsed,jobs=jobs,sha256=sources),indent=2)+'\n')
    print(name,'OK',elapsed,flush=True)

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('-j',type=int,default=6)
    ap.add_argument('--stage',choices=['Cache','Guard','both'],default='both')
    args=ap.parse_args()
    for z in json.loads(Path('protocol.json').read_text())['experiments']:
        if args.stage in [z['stage'],'both']:stage(z,args.j)
