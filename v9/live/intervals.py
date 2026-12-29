"""Per-condition seed-bootstrap intervals. Complements paired.csv."""
from pathlib import Path
from io import StringIO
import argparse,json
import numpy as np
import pandas as pd
P=argparse.ArgumentParser()
P.add_argument('folder',type=Path,nargs='+')
P.add_argument('--check',action='store_true')
args=P.parse_args()
params=json.loads(Path('protocol.json').read_text())['seed_bootstrap']
def levels(where):
    s=pd.read_csv(where/'streams.csv')
    count=s.seed.nunique()
    rng=np.random.default_rng(params['seed'])
    boot=rng.integers(0,count,size=(params['samples'],count))
    measures=['on_pct','reject_pct','late_pct','p95_ms','within_s','drained_s','cpu_ms','network_kb','hit_pct','plan_us']
    out=[]
    for (step,rate),d in [((0,0),s),*s.groupby(['step_us','mbps'])]:
        for (arm,gate),g in d.groupby(['arm','gate']):
            row=dict(step_us=step,mbps=rate,arm=arm,gate=gate,seeds=count)
            data=g.groupby('seed')[measures].mean()
            assert len(data)==count
            for metric in measures:
                x=data[metric].to_numpy()
                low,high=np.quantile(x[boot].mean(axis=1),params['interval'])
                row[metric]=x.mean()
                row[metric+'_lo']=low
                row[metric+'_hi']=high
            out.append(row)
    result=pd.DataFrame(out)
    for name,part,keys in [('macro',result[result.step_us==0],['arm','gate']),
                           ('levels',result[result.step_us>0],['step_us','mbps','arm','gate'])]:
        a=pd.read_csv(where/(name+'.csv')).set_index(keys).sort_index()[measures]
        b=part.set_index(keys).sort_index()[measures]
        assert a.index.equals(b.index) and np.allclose(a,b,rtol=1e-8,atol=1e-8)
    buf=StringIO()
    result.to_csv(buf,index=False,float_format='%.9g')
    f=where/'intervals.csv'
    if args.check:assert f.read_text()==buf.getvalue()
    else:f.write_text(buf.getvalue())
    print('PASS',where,len(out),'condition or macro intervals')
for folder in args.folder:levels(folder)
