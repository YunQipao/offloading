from pathlib import Path
import pandas as pd,numpy as np,sys
R=Path('results')
D=R/'tables';D.mkdir(exist_ok=True)
def save(a,name):a.to_csv(D/(name+'.csv'),index=False,float_format='%.10g')
old=Path('../v12/src/analyze.py').read_text()
old=old[:old.index('def sim():')].replace("['direct','shared','lite']","['shared']").replace('assert u.rpcs.gt(0).all() and','assert u.rpcs.sum()>0 and').replace("u.rpc_time_us/u.rpcs","u.rpc_time_us/u.rpcs.replace(0,np.nan)")
old=old.replace("('local','confirm')","('local','confirm','bound','cheap')").replace('u.rpcs.sum()*65536','int((u.rpcs*np.where(u.arm=="raw",65536,1)).sum())')
exec(old.replace("['direct','lite','shared']","['shared']"))
def stats(s,tag):
    a=s.groupby(['seed','arm']).on.mean().unstack()
    assert not a.isna().any().any()
    ix=np.random.default_rng(52700).integers(0,len(a),(10000,len(a)))
    rows=[]
    for k in a:
        if k=='shared':continue
        diff=(a[k]-a.shared).values
        samples=diff[ix].mean(1)
        rows.append(dict(arm=k,n=len(diff),diff=diff.mean(),lower=np.quantile(samples,.05),
                         lo=np.quantile(samples,.025),hi=np.quantile(samples,.975)))
    save(pd.DataFrame(rows),tag+'_ni')
def sim():
    a=pd.read_csv(R/'sim.csv.gz',dtype={'hash':str})
    assert len(a)==360*39+96*10
    keys=['seed','bw','rate','share','mc']
    assert a.groupby(keys).hash.nunique().eq(1).all() and not a.duplicated(keys+['arm']).any()
    assert (a.extra*5<=a.ind).all()
    a['on']=100*a.good/a.n;a['reject']=100*a.rejected/a.n
    a['late']=100*(a.n-a.good-a.rejected)/a.n
    a['cpu']=(a.base+a.extra+a.lookup)/200/a['all']
    a['kb']=(a.up+a.down+a.bg)/1000/a['all']
    a['plan_us']=a.plan_ns/a['all']/1000
    a['p99']=a.d99/1000;a['tries']=a.tests/a.batches
    a['hit']=a.hits/a.blocks*100
    m='on reject late cpu kb plan_us p99 tries hit'.split()
    z=a[(a.share==60)&(a.mc==5)]
    assert z.groupby('arm').n.sum().eq(345600).all()
    stats(z,'sim')
    save(z.groupby('arm',as_index=False)[m].mean(),'sim')
    save(z.groupby(['bw','rate','arm'],as_index=False)[m].mean(),'sim_cells')
    save(a[(a.seed<53112)&(a.rate==-4)&(a.bw!=100)].groupby(['share','mc','arm'],as_index=False)[m].mean(),'sensitivity')
def ci():
    x=pd.concat([pd.read_csv(R/f) for f in ['fire_days.csv','fire_days_dec.csv']])
    assert x.day.nunique()==41 and x.groupby(['method','workers','slots']).n.sum().nunique()==1
    x['on']=100*x.on_time/x.n;x['seconds']=x.total_ms/x.n/1000;x['p95']=x.p95_ms/1000
    x['read']=x.lookup_ms/x.n
    save(x.groupby(['workers','slots','method'],as_index=False)[['on','seconds','p95','read']].mean(),'ci')
for tag in sys.argv[1:] or ['local','remote','sim','ci','sustain','bound','cheap']:
    if tag=='sim':sim()
    elif tag=='ci':ci()
    else:
        live(tag)
        x=pd.read_csv(D/(tag+'_streams.csv'))
        if tag in ('local','bound','cheap'):stats(x,tag)
        else:
            g=x.groupby('arm').sum(numeric_only=True)
            g['remote_pct']=g.rpcs*100/g.opened
            g['mean_ms']=g.rpc_time_us/g.rpcs/1000
            save(g.reset_index()[['arm','rpcs','opened','remote_pct','mean_ms','rpc_out']],tag+'_rpc')
