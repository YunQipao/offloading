"""Summarize equal-weight conditions. Resample 30 paired seeds, not frames."""
import csv
import gzip
import json
from pathlib import Path
import numpy as np
import pandas as pd

from run import CASES, METHODS, SCENARIOS, audit

R = Path("results")
with gzip.open(R/'matched.csv.gz','rt') as f:
    assert json.loads(json.dumps(audit(list(csv.DictReader(f)))))==json.loads((R/'audit.json').read_text())
df = pd.read_csv(R/'matched.csv.gz',dtype={'hash':str,'flag_check':str})
assert not df.duplicated(['scenario','load','bw','seed','method']).any()
assert df.groupby(['seed','load']).hash.nunique().eq(1).all()
assert len(df)==len(CASES)*len(METHODS)
df['on_pct']=100*df.on_time/df.n
df['extra_pct']=100*df.extra_mc/df.ind_mc
df['input_kb_job']=df.input_kb/df.requests
df['copy_input_kb_job']=df.copy_input_kb/df.requests
df['output_kb_job']=(df.fg_kb-df.input_kb)/df.requests
df['refresh_kb_job']=df.bg_kb/df.requests
df['foreground_kb_job']=df.fg_kb/df.requests
df['sender_wait_ms_job']=df.sender_delay_us/(1000*df.requests)
df['tail_growth_s']=df.tail_growth_ms/1000
df['p95_s']=df.p95_ms/1000
df['p99_s']=df.p99_ms/1000
df['drain_s']=df.drain_ms/1000
df['mean_s']=df.mean_ms/1000
cols=['on_pct','extra_pct','mean_s','p95_s','p99_s','input_kb_job','copy_input_kb_job',
      'output_kb_job','refresh_kb_job','foreground_kb_job','sender_wait_ms_job','tail_growth_s','drain_s']
pair=[]
summary=[]
indices=np.random.default_rng(88051).integers(0,30,(10000,30))

def compare(meta,x,y,label):
    assert len(x)==len(y)==30 and x.index.equals(y.index)
    diff=(x.on_pct-y.on_pct).to_numpy()
    lo,hi=np.quantile(diff[indices].mean(axis=1),[.025,.975])
    pair.append(dict(**meta,comparison=label,diff_pp=diff.mean(),lo=lo,hi=hi,
                     p95_ratio=x.p95_s.mean()/y.p95_s.mean(),
                     mean_ratio=x.mean_s.mean()/y.mean_s.mean(),
                     fg_ratio=x.foreground_kb_job.mean()/y.foreground_kb_job.mean(),
                     wins=int((diff>0).sum()),losses=int((diff<0).sum())))

for load in ('all','stream','burst','batch'):
    for bw in ('all',10,100):
        rows=df
        if load!='all':rows=rows[rows.load==load]
        if bw!='all':rows=rows[rows.bw==bw]
        data=rows.groupby(['scenario','method','seed'])[cols].mean()
        for scenario in SCENARIOS:
            meta=dict(scenario=scenario,load=load,bw=bw)
            eco=data.loc[scenario,'eco',:]
            for method in METHODS:
                v=data.loc[scenario,method,:]
                z=rows[(rows.scenario==scenario)&(rows.method==method)]
                assert len(z)==30*(3 if load=='all' else 1)*(2 if bw=='all' else 1)
                summary.append(dict(**meta,method=method,flows=len(z),**v.mean().to_dict(),
                                    median_flow_p95_s=z.p95_s.median(),over_10s_p95=(z.p95_s>10).sum()))
                if method!='eco':compare(meta,eco,v,'eco-'+method)
            if scenario!='reference':compare(meta,eco,data.loc['reference','eco',:],'eco-reference')
pd.DataFrame(summary).to_csv(R/'summary.csv',index=False,float_format='%.8f')
pd.DataFrame(pair).to_csv(R/'paired.csv',index=False,float_format='%.8f')
