"""Audit physical wall-clock results. Each independent bootstrap unit is a seed."""
import argparse,hashlib,json
from pathlib import Path
import pandas as pd
import numpy as np
P=argparse.ArgumentParser()
P.add_argument('raw',type=Path,nargs='?',default=Path('results'))
P.add_argument('--output',type=Path)
P.add_argument('--first',type=int,default=30781)
P.add_argument('--seeds',type=int,default=20)
args=P.parse_args()
src=args.raw
out=args.output or src
out.mkdir(exist_ok=True,parents=True)
ids=list(range(args.first,args.first+args.seeds))
rates=[32,120]
steps=[20000,30000]
arms=['adaptive','direct','group','none','port']
batch=20
jobs=8
h=4
n=batch*jobs
def save(d,name):
    d.to_csv(out/(name+'.csv'),index=False,float_format='%.10g')
def read(name):
    d=pd.read_csv(src/(name+'.csv'))
    assert d.notna().all().all(),name
    return d
def check(d,grid):
    ix=pd.MultiIndex.from_product(grid.values(),names=grid.keys())
    assert d.set_index(list(grid)).sort_index().index.equals(ix.sort_values())
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
c=read('calibration')
r=read('requests')
a=read('trials')
b=read('batches')
step_vars=['seed','step_us']
keys=step_vars+['mbps','arm','gate']
dims=['step_us','mbps']
grid=dict(seed=ids,step_us=steps,mbps=rates,arm=arms,gate=[0,1])
check(a,grid)
check(b,dict(**grid,batch=range(batch)))
check(r,dict(seed=ids,step_us=steps,batch=range(batch),job=range(jobs)))
assert c.key.tolist()==list(range(52)) and c.input_bytes.eq(65536).all()
assert (c[['cpu_us','result_bytes','version_us']]>0).all().all()
assert (r.at_us==r.step_us*r.batch).all()
r['limit_us']=r.due_us-r.at_us
pieces=['k%d'%j for j in range(h)]
values=r[pieces].to_numpy()
assert values.min()>=0 and values.max()<len(c) and (np.diff(np.sort(values),axis=1)>0).all()
work=c.cpu_us.to_numpy()[values].sum(1)
assert np.logical_or.reduce([r.limit_us==work*factor//10 for factor in (17,21,25)]).all()
assert r.groupby(['seed','batch','job'])[['dst','limit_us',*pieces]].nunique().eq(1).all().all()
assert a.groupby(step_vars+['mbps']).order.nunique().eq(10).all() and a.order.between(0,9).all()
assert a.query_n.eq(n*h).all() and a.query_ns.gt(0).all() and a.pack_ns.gt(0).all()
assert a.periods.eq((batch*a.step_us+119999)//120000).all()
assert (a.peak_bytes<=96000).all() and (a.written_charged<=a.periods*96000*10).all()
assert (a.fast_bytes+a.bg_bytes==a.written_charged).all() and (a.refresh_bytes<=a.bg_bytes).all()
assert (a.hold_us<=a.blocked*((4096*8+a.mbps-1)//a.mbps)).all()
assert (a.wall_us>=a.last_job_us).all()
assert (a.up_bytes%65536==0).all()
assert b.query_ok.between(0,jobs*h).all() and (b.hits<=b.query_ok).all()
assert (b.local<=b.hits).all() and b.loc[b.batch==0,'hits'].eq(0).all()
assert b.loc[b.gate==0,'reject'].eq(0).all()
assert b.loc[b.arm=='none','copies'].eq(0).all()
assert (b.opened+b.hits+b.joins==(jobs-b.reject)*h).all()
assert b.trials.between(1,10).all() and (b.plan_ns>=0).all()
assert (b.issued_us>=b.step_us*b.batch).all() and (b.planned_us>=b.issued_us).all()
key=step_vars+['batch']
due=r.pivot(index=key,columns='job',values='due_us')
due=due.reindex(pd.MultiIndex.from_frame(b[key])).to_numpy()
done=b[['j%d'%j for j in range(jobs)]].to_numpy()
accept=done>0
correct=accept&(done<=due)
assert ((done==0).sum(1)==b.reject).all()
assert ((done>=b.planned_us.to_numpy()[:,None])|~accept).all()
assert (correct.sum(1)==b.on_time).all()
lat=(done-(b.batch*b.step_us).to_numpy()[:,None])/1000
b['accepted']=accept.sum(1)
b['end_us']=done.max(axis=1)
b['by_end']=(correct&(done<=(b.step_us*batch).to_numpy()[:,None])).sum(1)
b['lag_us']=b.issued_us-b.batch*b.step_us
b['gate_wait_us']=b.planned_us-b.issued_us-b.plan_ns/1000
b['plan_us']=b.plan_ns/1000
b['on_pct']=100*b.on_time/jobs
b['reject_pct']=100*b.reject/jobs
b['hits_pct']=100*b.hits/(jobs*h)
b['post_frame']=b.batch*b.step_us>=120000
totals='on_time by_end accepted reject query_ok hits local joins copies opened trials up_bytes down_bytes'.split()
g=b.groupby(keys)
z=g[totals].sum()
u=a.set_index(keys).sort_index()
for field in ['accepted','up_bytes','down_bytes']:
    assert z[field].equals(u[field]),field
assert g.end_us.max().equals(u.last_job_us)
assert u.checked.eq(u.accepted*h).all()
u=u.join(z.drop(columns=['accepted','up_bytes','down_bytes']))
for col in ('plan_us','lag_us','gate_wait_us'):
    u[col]=g[col].mean()
u['p95_plan_us']=g.plan_us.quantile(.95,interpolation='higher')
u['mean_ms']=g.apply(lambda v:lat[v.index,:][accept[v.index,:]].mean(),include_groups=False)
u['p95_ms']=g.apply(lambda v:np.quantile(lat[v.index,:][accept[v.index,:]],.95,method='higher'),include_groups=False)
u=u.reset_index()
u['on_pct']=100*u.on_time/n
u['reject_pct']=100*u.reject/n
u['late_pct']=100*(u.accepted-u.on_time)/n
u['arrivals_s']=jobs*1e6/u.step_us
u['within_s']=u.by_end*1e6/(batch*u.step_us)
u['drained_s']=u.on_time*1e6/u.wall_us
u['cpu_ms']=(u.pack_ns+u.query_ns)/(1e6*n)
u['pack_ms']=u.pack_ns/(1e6*n)
u['query_ms']=u.query_ns/(1e6*n)
u['query_timeout_pct']=100*(1-u.query_ok/u.query_n)
u['hit_pct']=100*u.hits/(n*h)
u['local_pct']=100*u.local/(n*h)
u['join_pct']=100*u.joins/(n*h)
u['copies_job']=u.copies/n
u['opened_job']=u.opened/n
u['tests_batch']=u.trials/batch
for item in ['up','down','bg','fast','refresh']:
    u[item+'_kb']=u[item+'_bytes']/(n*1000)
u['network_kb']=u.up_kb+u.down_kb+u.bg_kb
u['hold_job_us']=u.hold_us/n
assert np.allclose(u.on_pct+u.reject_pct+u.late_pct,100)
scores=('on_pct reject_pct late_pct mean_ms p95_ms arrivals_s within_s drained_s cpu_ms pack_ms query_ms query_timeout_pct hit_pct local_pct join_pct copies_job opened_job tests_batch plan_us p95_plan_us lag_us gate_wait_us up_kb down_kb bg_kb network_kb fast_kb refresh_kb hold_job_us').split()
assert (u.accepted>0).all() and np.isfinite(u[scores].to_numpy()).all()
save(u[keys+scores],'streams')
save(u.groupby(dims+['arm','gate'],as_index=False)[scores].mean(),'levels')
save(u.groupby(['arm','gate'],as_index=False)[scores].mean(),'macro')
save(b.groupby(dims+['arm','gate','batch'],as_index=False)[['on_pct','reject_pct','hits_pct','copies','plan_us','trials']].mean(),'trajectory')
save(b.groupby(dims+['arm','gate','post_frame'],as_index=False)[['on_pct','reject_pct','hits_pct','copies','plan_us','trials']].mean(),'phases')
boot=np.random.default_rng(88051).integers(0,len(ids),size=(10000,len(ids)))
rows=[]
def pair(step,rate,x,y,label):
    q=x.groupby('seed')[scores].mean()
    p=y.groupby('seed')[scores].mean()
    assert q.index.tolist()==p.index.tolist()==ids
    v=q-p
    entry=dict(step_us=step,mbps=rate,contrast=label,n=len(ids))
    for score in ['on_pct','reject_pct','cpu_ms','network_kb','p95_ms','plan_us','within_s','drained_s']:
        vals=v[score].to_numpy()
        lo,hi=np.quantile(vals[boot].mean(1),[.025,.975])
        entry[score]=vals.mean()
        entry[score+'_lo']=lo
        entry[score+'_hi']=hi
    rows.append(entry)
for (step,rate),w in [((0,0),u),*u.groupby(dims)]:
    for label,p in w.groupby('arm'):
        pair(step,rate,p[p.gate==1],p[p.gate==0],label+'_gate_minus_keep')
    for enabled,p in w.groupby('gate'):
        for comparator in [a for a in arms if a!='adaptive']:
            tag='gate' if enabled else 'keep'
            pair(step,rate,p[p.arm=='adaptive'],p[p.arm==comparator],tag+'_adaptive_minus_'+comparator)
save(pd.DataFrame(rows),'paired')
summary=dict(seeds=len(ids),first=ids[0],last=ids[-1],scenarios=4,trials=len(a),batches=len(b),job_positions=n*len(a),
    applied_checks=int(a.checked.sum()),queries=int(a.query_n.sum()),rejected=int(b.reject.sum()),
    opened=int(b.opened.sum()),copies=int(b.copies.sum()),paid_hits=int(b.hits.sum()),local_hits=int(b.local.sum()),
    merged=int(b.joins.sum()),uploads=int(a.up_bytes.sum()//65536),up_bytes=int(a.up_bytes.sum()),down_bytes=int(a.down_bytes.sum()),
    bg_count=int(a.bg_n.sum()),bg_bytes=int(a.bg_bytes.sum()),fg_direct_blocks=int(a.blocked.sum()),
    peak_store_bytes=int(a.peak_bytes.max()),direct_hold_us=int(a.hold_us.sum()),mean_cpu_us=float(c.cpu_us.mean()),
    mean_query_us=float(c.version_us.mean()),median_result_bytes=float(c.result_bytes.median()),
    actual_query_us=float(a.query_ns.sum()/a.query_n.sum()/1000),actual_compress_us=float(a.pack_ns.sum()/b.opened.sum()/1000),
    min_deadline_us=int(r.limit_us.min()),median_deadline_us=float(r.limit_us.median()),max_deadline_us=int(r.limit_us.max()),
    raw_sha256={f:digest(src/f) for f in ['calibration.csv','requests.csv','batches.csv','trials.csv','inputs.sha256','timing.txt','environment.txt']})
(out/'audit.json').write_text(json.dumps(summary,indent=2)+'\n')
print('PASS',len(a),'streams',len(b),'batches',n*len(a),'job positions')
