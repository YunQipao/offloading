"""Run one stage at a time from the project root. An existing run is never replaced."""
import argparse, concurrent.futures as cf, hashlib, json, subprocess, time
from pathlib import Path

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('tag',choices=['H','A4','B4','Zhu','He','X','Y','C','HeC'])
    arg.add_argument('-j',type=int,default=6)
    a=arg.parse_args()
    tag=a.tag
    doc=json.loads(Path('protocol.json').read_text())
    seeds=doc['external' if tag=='X' else 'seeds']
    extension=json.loads(Path('extension.json').read_text())
    if tag=='Y':
        seeds=list(range(*extension['secondary_days']))
        assert sha('data/new.csv')==extension['new_sha256']
    if tag in ['C','HeC']: seeds=list(range(*extension['secondary_B']))
    binary={'Zhu':'zhu','He':'he','HeC':'he'}.get(tag,'joint')
    exe='bin/'+binary
    suffix=[{'Y':'X','C':'B'}.get(tag,tag[0])] if binary=='joint' else []
    files=['protocol.json','extension.json',exe,'src/demand.hpp','src/launch.py','src/'+binary+'.cpp']
    files+=['src/'+name for name in {'joint':['controller.hpp','flow.hpp','kernel.hpp','group.inc'],'he':['he.hpp','cache_v3.cpp'],'zhu':['zhu.hpp']}[binary]]
    if tag=='X':
        assert sha('data/days.csv')==doc['days_sha256']
    if tag in ['A4','Zhu']:
        assert Path('runs/A/complete.json').is_file()
        files+=['src/stage_a.py']
    start=time.time()
    run=Path('runs',tag)
    hashes={f:sha(f) for f in files}
    run.mkdir(parents=True,exist_ok=False)
    (run/'private').mkdir()
    def one(s):
        with (run/'private'/f'{s}.log').open('w') as f:
            subprocess.run([exe,str(s),str(run)]+suffix,check=True,stdout=f,stderr=subprocess.STDOUT)
        print(tag,s,round(time.time()-start,1),flush=True)
        return s
    with cf.ThreadPoolExecutor(max_workers=a.j) as pool:
        assert sorted(pool.map(one,seeds))==seeds
    assert all(sha(f)==d for f,d in hashes.items())
    result=dict(stage=tag,seeds=seeds,wall_seconds=round(time.time()-start,2),workers=a.j,sha256=hashes)
    (run/'complete.json').write_text(json.dumps(result,indent=2)+'\n')
    print(tag,'ok',result['wall_seconds'])
if __name__=='__main__':
    if not __debug__: raise RuntimeError("assertions required")
    main()
