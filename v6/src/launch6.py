"""Run an isolated deterministic panel with private per-request audit flags."""
from pathlib import Path
import sys, time,subprocess,hashlib,json
from concurrent.futures import ThreadPoolExecutor

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    panel=sys.argv[1]
    cfg=json.loads(Path('protocol.json').read_text())[panel]
    app=cfg['app']
    out=Path('runs',panel)
    (out/'private').mkdir(parents=True,exist_ok=False)
    files=['protocol.json','src/launch6.py','src/protect.hpp','src/protect.py','src/build6.py','src/'+app+'.cpp',
           'bin/'+app,'../v5/src/guard.hpp','../v5/src/replay.hpp','../v5/src/build.py']
    if panel=='Joint':files+=['src/adaptive.hpp','src/engine.hpp']
    files += [str(p) for p in sorted(Path('bin/include').iterdir())]
    sha={p:digest(p) for p in files}
    start=time.monotonic()
    def task(seed):
        with open(out/'private'/f'{seed}.log','w') as output:
            subprocess.run(['bin/'+app,str(seed),str(out)],stdout=output,stderr=subprocess.STDOUT,check=True)
        print(panel,seed,round(time.monotonic()-start,2),flush=True)
    seeds=list(range(*cfg['range']))
    with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(task,seeds))
    assert all(digest(p)==h for p,h in sha.items())
    (out/'complete.json').write_text(json.dumps(dict(panel=panel,seeds=seeds,sha256=sha,jobs=6),indent=2)+'\n')
    print(panel,'complete')
