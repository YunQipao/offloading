"""Reconstruct exploratory paired estimates from the raw station table."""
from pathlib import Path
import hashlib,json
import pandas as pd
import numpy as np
R=Path("results")
def digest(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def save(df,name):
    df.to_csv(R/(name+'.csv'),index=False,float_format='%.10g')
raw=R/'sites.csv.gz'
d=pd.read_csv(raw,dtype={'trace':str})
inputs=['seed','mbps','load']
flow=inputs+['arm','gate']
band=['mbps','load']
sets=[range(31500,31516),[10,25],[100,175,250,350],['eco','greedy','none'],[0,1],range(10)]
ix=pd.MultiIndex.from_product(sets,names=flow+['station'])
assert d.set_index(flow+['station']).sort_index().index.equals(ix.sort_values())
assert d.cpu_pct.eq(100).all() and d.notna().all().all()
assert (d.groupby(inputs).trace.nunique()==1).all()
assert (d.groupby(['seed','load']).trace.nunique()==1).all()
assert (d.groupby(inputs+['station']).n.nunique()==1).all()
assert d.byend.between(0,d.ontime).all() and d.ontime.between(0,d.n-d.flagged).all()
assert d.query_loss_all[d.gate.eq(0)].eq(0).all() and d.query_loss_all[d.gate.eq(1)].sum()>0
assert (d.extra_mc*5<=d.admitted_mc).all()
d['cpu_util']=d.cpu_us/5760000
d['nic_util']=(d.fg_us+d.bg_us)/5760000
d['rejected']=d.gate*d.flagged
d['late_served']=d.n-d.ontime-d.rejected
for r,util in [('core','cpu_util'),('nic','nic_util')]:
    assert d[util].between(0,100).all()
    d[r+'_growth']=d[r+'_last']-d[r+'_first']
    assert d[r+'_peak'].ge(d[r+'_last']).all() and d[r+'_peak'].ge(d[r+'_first']).all()
d['worst_growth']=d[['core_growth','nic_growth']].max(axis=1)
fields='n ontime byend rejected late_served flagged'.split()
means='cpu_util nic_util core_first core_last core_growth core_tail nic_first nic_last nic_growth nic_tail'.split()
maxima=['core_peak','nic_peak','worst_growth']
groups=d.groupby(flow)
a=groups[fields].sum().join(groups[means].mean()).join(groups[maxima].max()).reset_index()
assert (a.n==a.load*576/10).all()
def metrics(x):
    x['ratio']=100*x.ontime/x.n
    x['drop']=100*x.rejected/x.n
    x['late']=100*x.late_served/x.n
    x['goodput']=x.ontime/576
    x['within']=x.byend/576
    x['bad_growth']=100*(x.worst_growth>1000).astype(float)
    assert np.allclose((x.ratio+x['drop']+x.late)[x.n>0],100)
metrics(a)
metrics(d)
scores=['ratio','drop','late','goodput','within']+means+maxima+['bad_growth']
save(a.groupby(band+['arm','gate'],as_index=False)[scores].mean(),'summary')
save(d.groupby(band+['arm','gate','station'],as_index=False)[scores].mean(),'stations')
rng=np.random.default_rng(88051)
boot=rng.integers(0,16,size=(10000,16))
def paired(g,label,x,y):
    xx=x.set_index('seed').sort_index()[scores]
    yy=y.set_index('seed').sort_index()[scores]
    assert len(xx)==len(yy)==16 and xx.index.equals(yy.index)
    r={'mbps':g.mbps.iat[0],'load':g.load.iat[0],'contrast':label}
    for k in ['ratio','goodput','within','core_growth','nic_growth','worst_growth']:
        z=(xx[k]-yy[k]).to_numpy()
        lo,hi=np.quantile(z[boot].mean(1),[.025,.975])
        r[k]=z.mean();r[k+'_lo']=lo;r[k+'_hi']=hi
    return r
rows=[]
for _,g in a.groupby(band):
    for arm,h in g.groupby('arm'):
        rows.append(paired(g,arm+'_gate_minus_keep',h[h.gate==1],h[h.gate==0]))
    for gate,h in g.groupby('gate'):
        for arm in ['greedy','none']:
            rows.append(paired(g,('gate' if gate else 'keep')+'_eco_minus_'+arm,h[h.arm=='eco'],h[h.arm==arm]))
save(pd.DataFrame(rows),'paired')
summary=dict(cases=len(a)//6,arms=len(a),station_rows=len(d),scored_inputs=int(a.n.sum()//6),
             flagged_kept=int(a[a.gate==0].flagged.sum()),flagged_kept_on_time=0,
             rejected=int(a[a.gate==1].rejected.sum()),query_loss_including_warmup=int(d[d.station==0].query_loss_all.sum()),
             raw_sha256=digest(raw),build_sources_sha256=digest(R/'source.sha256'))
(R/'audit.json').write_text(json.dumps(summary,indent=2)+'\n')
print(summary)
