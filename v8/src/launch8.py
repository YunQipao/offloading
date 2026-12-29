"""Build a paired panel and verify every input and output mask before aggregation."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import json,sys,os,subprocess,hashlib,time,random
P=json.loads(Path('protocol.json').read_text())
def grid(panel):
    rows=[]
    def add(arms,lo,n,loads,rates,**opts):
        for name in loads:
            for bw in rates:
                for s in range(lo,lo+n):
                    cfg=dict(load=name,bw=bw,seed=s,nodes=10,cap=3600,ttl=24,cpu=100,share=-1,
                             intensity=100,tier=0,factor=5,lag=0,pieces=0)
                    cfg.update(opts)
                    rows.append((cfg,arms.split()))
    loads=P['load'];rates=P['mbps']
    if panel=='pilot':
        add('pace eco switch none edf greedy four eight sixteen full oldgate eco_fast',11591,6,loads,rates)
    if panel=='main':
        start,end=P['main_seeds']
        add(P['main_arms'],start,end-start,loads,rates)
    if panel=='cpu':
        for speed in P['cpu_percent_of_original']:
            add('pace eco switch edf greedy none amadeo zhu_early',12200,20,['burst','batch'],[10,100],cpu=speed)
    if panel=='parts':
        add('pace eco greedy none key open strict four eight sixteen full oldgate fill eco_fast slack',12300,20,['burst','batch','dense'],[5,25,100])
    if panel=='time':
        for arm in ['pace','eco','greedy','edf','none']:
            for mult in [1,10]:
                add(arm,12400,8,['stream','batch','burst'],[5,100],lag=mult)
    if panel=='load':
        for scale in [25,60,100,140,190]:
            add('pace eco greedy edf none amadeo zhu_early',12500,16,['stream'],[10,25,100],intensity=scale)
    if panel=='reuse':
        for share in [0,15,50,100,101,102]:
            add('pace eco greedy edf none amadeo zhu_early',12600,16,['stream','batch'],[10,100],share=share)
    if panel=='scale':
        for nodes in [4,10,20,32]:
            add('eco pace edf greedy',12700,12,['stream'],[10,100],nodes=nodes,intensity=10*nodes)
        for blocks in [1,4,10]:
            add('eco pace edf greedy',12700,12,['batch'],[10,100],pieces=blocks)
    if panel=='sensitivity':
        for opt in [dict(),dict(ttl=6),dict(ttl=120),dict(cap=288),dict(cap=0),dict(factor=10),dict(factor=20),dict(tier=-3),dict(tier=4)]:
            add('pace eco greedy none',12800,12,['burst'],[10,100],**opt)
    assert rows
    return rows

def ticket(payload):
    panel,index,cfg,arms=payload
    d=Path('runs')/panel/str(index)
    d.mkdir(parents=True,exist_ok=True)
    seed=cfg['seed']
    exe='bin/bench8' if cfg['nodes']==10 else 'bin/scale'+str(cfg['nodes'])
    spec=[exe,str(d)]+[str(cfg[k]) for k in 'seed load bw cap ttl cpu share intensity tier factor lag pieces'.split()]
    order=arms.copy()
    random.Random(index*99871+seed).shuffle(order)
    spec+=order
    env=cfg['load']+'_'+str(cfg['bw'])+'_'+str(cfg['cap'])
    f=d/f'scores_{env}_{seed}.csv'
    if not (d/'ok').exists():
        r=subprocess.run(spec,capture_output=True,text=True)
        if r.returncode:
            raise RuntimeError((spec,r.stdout[-500:],r.stderr[-1500:]))
    a=pd.read_csv(f,dtype={'hash':str,'flag_check':str})
    assert a.method.tolist()==order*(2 if cfg['lag'] else 1)
    for name in ['hash','n','requests','seed','ind_mc','blocks']:
        assert a[name].nunique()==1
    assert (a.base_mc+a.extra_mc<=a.ind_mc).all()
    assert ((a.extra_mc+a.pre_mc)*5<=a.ind_mc).all()
    assert (a.queries*25==a.lookup_mc).all()
    assert a.peak_kb.max()<=3600
    assert a.seed.eq(seed).all() and a.env.eq(env).all()
    if cfg['lag']:
        a['feedback']=[0,cfg['lag']]
    else:a['feedback']=0
    masks=np.fromfile(d/'private'/f'{env}_{seed}.u32',dtype='<u4')
    assert len(masks)==a.n.iloc[0] and (masks<2**len(order)).all()
    valid=a.tail(len(order))
    for i,m in enumerate(order):
        assert int(((masks>>i)&1).sum())==valid.iloc[i].on_time
    if 'eco' in order:
        e=(masks>>order.index('eco'))&1
        a['rescued_by_eco']=[int((e> ((masks>>order.index(m))&1)).sum()) for m in a.method]
        a['harmed_by_eco']=[int((e< ((masks>>order.index(m))&1)).sum()) for m in a.method]
    for k,v in cfg.items():a[k]=v
    a['panel']=panel
    a['case']=index
    (d/'ok').write_text(json.dumps(spec))
    return a

def run(panel):
    rows=grid(panel)
    start=time.time()
    print(panel,len(rows),time.ctime(),flush=True)
    workers=1 if panel=='time' else int(os.getenv('JOBS','7'))
    name=Path('results')/(panel+'.csv.gz')
    checks={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path('protocol.json'),Path('src/launch8.py'),Path('src/bench8.cpp'),Path('src/build8.py'),Path('src/choice8.hpp'),*sorted(Path('bin/include').glob('*')),*sorted(Path('bin').glob('bench8')),*sorted(Path('bin').glob('scale*')),Path('src/dgma/actor.bin'),Path('src/amadeo8.hpp'),Path('src/dgma8.hpp'),Path('src/dgma/rule.hpp')] if f.is_file()}
    job=Path('runs')/panel
    job.mkdir(exist_ok=True,parents=True)
    lock=job/'sources.json'
    if lock.exists():assert json.loads(lock.read_text())==checks
    else:lock.write_text(json.dumps(checks))
    dfs=[]
    with ThreadPoolExecutor(workers) as pool:
        for i,a in enumerate(pool.map(ticket,[(panel,i,*r) for i,r in enumerate(rows)])):
            dfs.append(a)
            if i%50==49:print(panel,i+1,round(time.time()-start,2),flush=True)
    df=pd.concat(dfs,ignore_index=True)
    df.to_csv(name,index=False,compression=dict(method='gzip',mtime=0),float_format='%.12g')
    print('done',panel,len(df),round(time.time()-start,2),flush=True)
    Path('results',panel+'_audit.json').write_text(json.dumps(dict(panel=panel,inputs=len(rows),rows=len(df),
        scored_positions=sum(int(d.n.iloc[0]) for d in dfs),workers=workers,sources=checks,sha256=hashlib.sha256(name.read_bytes()).hexdigest()),indent=2)+'\n')
if __name__=='__main__':
    for panel in sys.argv[1:]:run(panel)
