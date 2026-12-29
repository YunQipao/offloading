"""Apply a small source diff to a separate build. Does not modify the original code."""
import csv, hashlib, json, os, shutil, subprocess, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
import numpy as np
import pandas as pd

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run():
    sources=(list(Path('src').glob('*.hpp'))+[Path('src/joint.cpp'),Path('src/group.inc')])
    build=Path('bin/bounded')
    build.mkdir(parents=True,exist_ok=False)
    for f in sources: shutil.copy(f,build)
    patch=Path('extensions/bounded.patch')
    subprocess.run(['patch','-d',str(build),'-p1'],input=patch.read_bytes(),check=True)
    subprocess.run([os.environ.get('CXX','g++'),'-O3','-std=c++17',str(build/'joint.cpp'),'-o',str(build/'joint')],check=True)
    paths=['days','new','third']
    expected=[json.loads(Path('protocol.json').read_text())['days_sha256'],
              json.loads(Path('extension.json').read_text())['new_sha256'],
              'c68605aff867f4c4fa12b5103d47692b1fba4f49d8bd6a7ca3f9836b306c5796']
    dates=[]
    for k,h in zip(paths,expected):
        f=Path('data',k+'.csv')
        assert sha(f)==h
        dates.extend(pd.read_csv(f)[['seed','date','workday']].to_dict('records'))
    assert len(dates)==len({r['date'] for r in dates})==90
    started=time.time()
    target=Path('runs/Limits')
    (target/'private').mkdir(parents=True,exist_ok=False)
    def launch(seed):
        with (target/f'private/{seed}.log').open('w') as f:
            subprocess.run([str(build/'joint'),str(seed),str(target),'X'],stdout=f,stderr=subprocess.STDOUT,check=True)
    with ThreadPoolExecutor(max_workers=int(os.environ.get('JOBS',6))) as pool:
        list(pool.map(launch,[r['seed'] for r in dates]))
    results=Path('results')
    original=pd.read_csv(results/'methods.csv.gz',dtype={'hash':str})
    methods=[];pairs=[];rechecks=0
    for r in dates:
        s=r['seed']
        tag='XYZ'[(s-7200)//100]
        z=pd.read_csv(target/f'methods_{s}.csv',dtype={'hash':str}).assign(tag=tag,date=r['date'],workday=r['workday'])
        assert len(z)==16 and z.seed.eq(s).all()
        for env,a in z.groupby('env'):
            ref=np.fromfile(target/f'private/{env}_{s}.u16',dtype='<u2')
            assert len(a)==8 and a.n.eq(len(ref)).all() and a.hash.nunique()==1 and ref.max()<256
            flags={}
            for i,x in enumerate(a.itertuples()):
                flag=(ref & (1<<i))>0
                assert flag.sum()==x.on_time and x.queries*25==x.lookup_mc
                flags[x.method]=flag
                if tag!='Z' and 'bounded' not in x.method:
                    y=original[(original.seed==s)&(original.env==env)&(original.method==x.method)]
                    assert len(y)==1
                    for k in ['hash','n','on_time','base_mc','extra_mc','queries','hits','tx_kb','mean_ms']:
                        assert y.iloc[0][k]==getattr(x,k),k
                    rechecks+=1
            for u in ['async_bounded','async_bounded_open']:
                for v in ['merge','async_full','async_open','full','async_bounded']:
                    if u==v:continue
                    w=int((flags[u]&~flags[v]).sum());l=int((flags[v]&~flags[u]).sum())
                    pairs.append(dict(tag=tag,env=env,new=u,reference=v,seed=s,n=len(ref),rescued=w,harmed=l,net=w-l))
        methods.append(z)
    assert rechecks==720
    info=dict(dates=len(dates),matches=rechecks,seconds=round(time.time()-started,2),sources={str(p):sha(p) for p in sources+[patch,Path('extensions/study.py')]})
    (results/'limits.json').write_text(json.dumps(info,indent=2)+'\n')
    for name,df in [('limits',pd.concat(methods)),('limit_pairs',pd.DataFrame(pairs))]:
        df.to_csv(results/(name+'.csv.gz'),index=False,compression=dict(method='gzip',mtime=0))
    print('Extra checks passed',rechecks,flush=True)
if __name__=='__main__':
    if not __debug__: raise RuntimeError("Enable assertions")
    run()
