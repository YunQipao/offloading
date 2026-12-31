from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import t
R=Path('results')
x=pd.read_csv(R/'sim.csv.gz',dtype={'hash':str})
keys=['seed','bw','rate','mc','share']
assert len(x)==360*46+96*11 and not x.duplicated(keys+['arm']).any()
assert x.groupby(keys).hash.nunique().eq(1).all()
assert (x.extra*5<=x.ind).all() and (x.good+x.rejected<=x.n).all()
x['on']=100*x.good/x.n
x['reject']=100*x.rejected/x.n
x['work']=(x.base+x.extra+x.lookup)/200/x['all']
x['traffic']=(x.up+x.down+x.bg)/1000/x['all']
x['p99']=x.d99/1000
x['plan']=x.plan_ns/1000/x.batches
x['cpu']=x.service_us/1000/x['all']
x['controller']=x.controller_ns/1000/x['all']
metrics='on reject work traffic p99 plan cpu controller'.split()
for k in 'base extra lookup up down bg ind'.split():
    x[k]=x[k]/x['all']/(1000 if k in ['up','down','bg'] else 200)
x['hit']=100*x.hits/x.blocks
x['trials']=x.tests/x.batches
main=x[(x.mc==5)&(x.share==60)]
assert main.groupby('arm').n.sum().eq(345600).all()
def save(df,name):
    df.to_csv(R/(name+'.csv'),index=False,float_format='%.12g')
save(main.groupby('arm',as_index=False)[metrics+'base extra lookup up down bg ind hit trials'.split()].mean(),'cost')
def panel(d):
    assert d.groupby(['arm','seed']).size().nunique()==1
    return {k:g.groupby('seed')[metrics].mean() for k,g in d.groupby('arm')}
out=[]
def compare(group,cell,p,base='swift',other=None):
    for key,a in p.items():
        b=p[base] if other is None else other[key]
        assert a.index.equals(b.index)
        diff=a-b
        n=len(a)
        for k in metrics:
            ref=(key+'@'+base if other is not None else base)
            delta=diff[k].mean()
            se=diff[k].std()/np.sqrt(n)
            half=t.ppf(.975,n-1)*se
            pv=2*t.sf(abs(delta/se),n-1) if se else (1. if delta==0 else np.nan)
            if key==ref:pv=np.nan
            out.append([group,cell,key,k,n,a[k].mean(),a[k].std(),ref,b[k].mean(),delta,delta-half,delta+half,pv])
a=panel(main)
compare('main','all',a)
compare('ablation','all',{k:v for k,v in a.items() if k.startswith('swift')})
for arm in ['hecache','zhucache','amadeo']:
    compare('enhancement',arm,{k:v for k,v in a.items() if k.startswith(arm+'_')},arm+'_native')
controls='swift shared lite heft hecache_native zhucache_native amadeo_native hecache_all hecache_aligned zhucache_all amadeo_all'.split()
for var,levels,center in [('bw',[10,25,100],25),('rate',[2,6,0,-4],6),('mc',[1,5,25],5),('share',[0,60,95],60)]:
    d=main if var in ('bw','rate') else x[(x.seed<53112)&(x.rate==-4)&(x.bw!=100)]
    if var=='mc':d=d[d.share==60]
    if var=='share':d=d[d.mc==5]
    d=d[d.arm.isin(controls)]
    panels={v:panel(d[d[var]==v]) for v in levels}
    for v,p in panels.items():
        compare('sensitivity',var+'='+str(v),p)
        if v!=center:compare('change',var+'='+str(v),p,var+'='+str(center),panels[center])
df=pd.DataFrame(out,columns='group cell arm metric seeds mean sd reference ref_mean delta ci_low ci_high p'.split())
def holm(p):
    a=p.dropna().sort_values()
    return (a*np.arange(len(a),0,-1)).cummax().clip(upper=1).reindex(p.index)
df['p_holm']=df.groupby(['group','cell']).p.transform(holm)
save(df,'statistics')
save(main.groupby(['seed','arm'],as_index=False)[metrics].mean(),'seeds')
print(len(df),'summaries')
print(df[(df.group=='ablation')&(df.metric=='on')].to_string(index=False))
