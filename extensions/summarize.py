"""Paired estimates for the extended, capped multi-block study."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import pandas as pd
from tables import load,ci,write,G

def main():
    d,p=load('limits'),load('limit_pairs')
    assert len(d)==90*8*2 and d.date.nunique()==90
    assert d.groupby(['env','seed'])[['n','hash']].nunique().eq(1).all().all()
    d['rate']=100*d.on_time/d.n
    d['cpu_mc']=(d.base_mc+d.extra_mc+d.lookup_mc)/d.n
    d['lookup_pct']=100*d.queries/d.blocks
    d['tx_kb_job']=d.tx_kb/d.n
    d['extra_pct']=100*d.extra_mc/d.mc
    d['us_per_job']=d.epochs*d.mean_us/d.n
    g=d.groupby(G)
    means=g[['rate','mean_ms','p95_ms','cpu_mc','lookup_pct','copies','extra_pct','us_per_job','tx_kb_job']].mean()
    write(g[['n','on_time']].sum().join(means).reset_index(),'limits')
    write(d.groupby(G+['workday']).agg(days=('date','size'),rate=('rate','mean'),mean_ms=('mean_ms','mean')).reset_index(),'limit_daytypes')
    pairs=[]
    for (tag,env,u,v),a in p.groupby(['tag','env','new','reference']):
        a=a.set_index('seed').sort_index()
        sub=d[(d.tag==tag)&(d.env==env)]
        x,y=[sub[sub.method==k].set_index('seed').sort_index() for k in (u,v)]
        assert len(a)==30 and (x.on_time-y.on_time==a.net).all() and (a.rescued-a.harmed==a.net).all()
        pairs.append(dict(tag=tag,env=env,new=u,reference=v,**ci(100*a.net/a.n),rescued=a.rescued.sum(),
                          harmed=a.harmed.sum(),net=a.net.sum(),delta_cpu=(x.cpu_mc-y.cpu_mc).mean(),
                          delta_p95=(x.p95_ms-y.p95_ms).mean()))
    write(pd.DataFrame(pairs),'limit_pairs')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
