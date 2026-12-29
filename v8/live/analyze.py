"""Check actual wall-clock trials; report paired batch contrasts."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

R=Path(sys.argv[1] if len(sys.argv)>1 else 'results')
s=pd.read_csv(R/'trials.csv',dtype={'plan_hash':str})
q=pd.read_csv(R/'requests.csv')
cal=pd.read_csv(R/'calibration.csv')
assert len(cal)==52 and set(cal.key)==set(range(52))
assert cal.raw_bytes.eq(65536).all()
assert (cal.median_cpu_us-cal.mc*20).abs().max()<11
methods=['pace','eco','greedy','edf','none','amadeo']
n=s.seed.nunique()
assert n>0 and len(q)==n*24 and len(s)==n*24
assert set(s.seed)==set(q.seed)
assert set(s.method)==set(methods)
assert set(s.mbps)=={8,80} and set(s.shared)=={0,1}
assert not s.duplicated(['seed','shared','mbps','method']).any()
assert not s.duplicated(['seed','shared','mbps','order']).any()
assert not q.duplicated(['seed','shared','job']).any()
assert s.plan_ns.gt(0).all() and s.cpu_ns.gt(0).all()
assert (s.remote*cal.payload_bytes.min()<=s.bytes).all()
assert (s.remote*cal.payload_bytes.max()>=s.bytes).all()
f=s[[f'job{j}_us' for j in range(12)]].to_numpy()
assert (f>0).all() and (f.max(axis=1)*1000<=s.wall_ns).all()
assert set(q.job)==set(range(12)) and set(q.shared)=={0,1}
key=['seed','shared']
dues=q.pivot(index=key,columns='job',values='due_us')
due=dues.reindex(pd.MultiIndex.from_frame(s[key])).to_numpy()
assert np.isfinite(due).all()
inputs=q.melt(id_vars=key+['dst','job','due_us'],value_vars=[f'key{k}' for k in range(4)],value_name='chunk')
assert not inputs.duplicated(key+['dst','chunk']).any()
count=inputs.groupby(key).chunk.nunique().rename('count')
assert (s.compressions-s.copies==s.merge(count,on=key)['count']).all()
assert s[s.shared.eq(0)].compressions.eq(48).all()
assert s[s.method.isin(['amadeo','edf','none'])].copies.eq(0).all()
expected=inputs.merge(cal,left_on='chunk',right_on='key',validate='many_to_one').groupby(key+['job','due_us']).mc.sum().reset_index()
assert len(expected)==len(q) and set(expected.due_us/(2*expected.mc)).issubset({11.,15.,19.})
on=f<=due
s['on_pct']=100.*on.mean(axis=1)
s['mean_ms']=f.mean(axis=1)/1e3
s['cpu_ms']=s.cpu_ns/(1e6*12)
s['plan_us']=s.plan_ns/1000
s['wire_kb']=s.bytes/12000
s['wall_ms']=s.wall_ns/1e6
stats=['on_pct','mean_ms','cpu_ms','plan_us','wire_kb','copies','tests','wall_ms']
levels,pairs=[],[]
boot=np.random.default_rng(495313).integers(n,size=(10000,n))
for label,t in [('overall',s)]+[(f'{"shared" if m else "unique"}_{b}',g) for (m,b),g in s.groupby(['shared','mbps'])]:
    z=t.groupby(['method','seed'])[stats].mean()
    for method in methods:
        g=t[t.method.eq(method)].sort_values(['seed','shared','mbps'])
        a=t[t.method.eq('eco')].sort_values(['seed','shared','mbps'])
        levels.append(dict(env=label,method=method,batches=len(g),jobs=len(g)*12,**g[stats].mean().to_dict(),
                           p95_ms=np.quantile(f[g.index],.95)/1e3,plan95_us=np.quantile(g.plan_us,.95)))
        if method=='eco':
            continue
        diff=z.loc['eco']-z.loc[method]
        won=(on[a.index]&~on[g.index]).sum()
        lost=(~on[a.index]&on[g.index]).sum()
        assert abs(100*(won-lost)/(len(a)*12)-diff.on_pct.mean())<1e-9
        row=dict(env=label,reference=method,same_plans=int((a.plan_hash.to_numpy()==g.plan_hash.to_numpy()).sum()),
                 batches=len(a),gained=won,lost=lost)
        for field in ['on_pct','cpu_ms','plan_us','wire_kb']:
            v=diff[field].to_numpy()
            row[field]=v.mean()
            row[field+'_lo'],row[field+'_hi']=np.quantile(v[boot].mean(axis=1),[.025,.975])
        pairs.append(row)
for fname,data in [('levels',levels),('paired',pairs)]:
    df=pd.DataFrame(data)
    df.to_csv(R/(fname+'.csv'),index=False,float_format='%.6f')
    print(df.head(6).round(3).to_string(index=False))
