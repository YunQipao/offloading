"""Reproduce public results without the private traces. Run from v5."""
from pathlib import Path
import numpy as np
import pandas as pd
import json

R=Path('results')
T=R/'tables'
P=json.loads(Path('protocol.json').read_text())['inference']

def save(df,name):
    T.mkdir(exist_ok=True)
    df.to_csv(T/(name+'.csv'),index=False,float_format='%.8f',lineterminator='\n')

def paired(x,metric,out):
    x=np.asarray(x,dtype='float64')
    assert np.isfinite(x).all()
    idx=np.random.default_rng(P['random_state']).integers(len(x),size=(P['bootstrap'],len(x)))
    low,high=np.quantile(x[idx].mean(axis=1),[.025,.975])
    out.update({metric:x.mean(),metric+'_lo':low,metric+'_hi':high})

def main_panels():
    d=pd.read_csv(R/'scores.csv.gz',dtype={'hash':str})
    f=pd.read_csv(R/'updates.csv.gz')
    p=pd.read_csv(R/'pairs.csv.gz')
    assert (len(d),len(p),len(f))==(3690,11610,25920)
    group=['env','seed']
    assert not d.duplicated(group+['method']).any()
    assert d.groupby(group)[['hash','n','ind_mc']].nunique().eq(1).all().all()
    assert d.groupby(['env','method']).size().eq(30).all()
    assert d.on_time.between(0,d.n).all() and (25*d.queries==d.lookup_mc).all()
    assert not p.duplicated(group+['new','reference']).any()
    for z in ['new','reference']:
        p=p.merge(d[group+['method','n','on_time']].rename(columns={'method':z,'on_time':'met_'+z}),
                  on=group+['n',z],how='left',validate='many_to_one')
    assert (p.met_new-p.met_reference==p.net).all() and (p.rescued-p.harmed==p.net).all()
    assert not f.duplicated(group+['method','frame']).any()
    assert f.groupby(group+['method']).size().eq(48).all()
    limited=f.loc[(f.frame>2)&f.method.isin(['cap','joint','strong','mid'])]
    assert limited.max_new_fraction.max()<=.080000001 and limited.U.max()<=.800000001 and f.max_fill.max()<=1
    d['on_pct']=100*d.on_time/d.n
    d['cpu_mc']=(d.base_mc+d.extra_mc+d.lookup_mc)/d.n
    d['extra_pct']=100*d.extra_mc/d.ind_mc
    d['tx_gb']=d.tx_kb/1e6
    d['write_gb']=d.write_kb/1e6
    d['U_frame']=d.U/44
    d['hit_pct']=100*d.hits/d.blocks
    d['query_pct']=100*d.queries/d.blocks
    cols='on_pct mean_ms p95_ms cpu_mc extra_pct hit_pct query_pct write_gb U_frame tx_gb copies accepted offers joins us_job'.split()
    save(d.groupby(['env','method'])[cols].mean().reset_index(),'means')
    key=group+['method']
    f['write_gb']=f.write_kb/1e6
    f['global_pct']=100*f.global_hits/f.n
    f['local_pct']=100*f.local_hits/f.n
    fcols='global_pct local_pct write_gb U max_new_fraction max_fill plan_ms'.split()
    save(f.groupby(['env','method','frame'])[fcols].mean().reset_index(),'frames')
    a=f.groupby(key).write_gb.sum().to_frame('full_gb')
    a['max_fraction']=f[f.frame>2].groupby(key).max_new_fraction.max()
    b=f[f.frame>4].groupby(key)
    assert (b.write_kb.sum()==d.set_index(key).loc[a.index,'write_kb']).all()
    a['plan_ms']=b.plan_ms.mean()
    a['possible_pct']=100*b.global_hits.sum()/b.n.sum()
    a['shock_pct']=f[f.frame.isin([17,33])].groupby(key).global_pct.mean()
    save(a.groupby(['env','method']).agg({'full_gb':'mean','max_fraction':'max','plan_ms':'mean',
                                         'possible_pct':'mean','shock_pct':'mean'}).reset_index(),'cache')
    out=[]
    for env,data in d.groupby('env'):
        if env in ['g_conflict','g_clear']: continue
        names=data.method.unique()
        for new in (['cap','joint'] if env.startswith('b') else ['new','cpu','open']):
            for ref in names:
                if new==ref:continue
                cand=data[data.method==new].set_index('seed').sort_index()
                base=data[data.method==ref].set_index('seed').sort_index()
                assert cand.index.equals(base.index) and len(cand)==30
                row=dict(env=env,new=new,reference=ref)
                a=p[(p.env==env)&(p.new==new)&(p.reference==ref)]
                if a.empty:
                    a=p[(p.env==env)&(p.new==ref)&(p.reference==new)]
                    a=a.rename(columns={'rescued':'harmed','harmed':'rescued'})
                assert len(a)==30
                row.update(n=a.n.sum(),rescued=a.rescued.sum(),harmed=a.harmed.sum(),
                           net=a.rescued.sum()-a.harmed.sum(),seeds_won=(cand.on_time>base.on_time).sum())
                for c in ['on_pct','p95_ms','mean_ms','cpu_mc','tx_gb','write_gb','copies']:
                    paired(cand[c]-base[c],c,row)
                out.append(row)
    save(pd.DataFrame(out),'deltas')

def real():
    s=pd.read_csv(R/'sql.csv')
    h=pd.read_csv(R/'sql_extra.csv')
    assert len(h)==44 and (h.writes==h.slow_writes+h.fast_writes).all()
    x=pd.concat([s,h],ignore_index=True)
    assert x.groupby(['instance_id','capacity']).method.nunique().eq(6).all()
    assert x.groupby(['instance_id'])[['requests','cached','valid','ready','frames']].nunique().eq(1).all().all()
    assert (x.max_fill<=x.capacity).all() and (x.covered<=x.ready).all()
    agg=x.groupby(['capacity','method'])[['requests','cached','valid','ready','covered','writes']].sum()
    agg['coverage_pct']=100*agg.covered/agg.valid
    agg['of_cached_pct']=100*agg.covered/agg.cached
    save(agg.reset_index(),'sql')
    x['cov']=100*x.covered/x.valid
    out=[]
    for k,t in x.groupby('capacity'):
        for m in ['cap','hybrid','hybrid2','lru2']:
            for ref in ['density','lru','lru2','cap']:
                if ref==m:continue
                a=t[t.method==m].set_index('instance_id').sort_index()
                b=t[t.method==ref].set_index('instance_id').sort_index()
                r=dict(capacity=k,new=m,reference=ref,instances_won=(a.covered>b.covered).sum())
                paired(a['cov']-b['cov'],'coverage_pp',r)
                paired(a.writes-b.writes,'writes',r)
                out.append(r)
    save(pd.DataFrame(out),'sql_by_instance')
    c=pd.read_csv(R/'ci.csv')
    days=pd.read_csv(R/'ci_days.csv')
    cp=pd.read_csv(R/'ci_pairs.csv')
    assert len(c)==24 and len(cp)==60 and len(days)==480
    c['on_pct']=100*c.on_time/c.n
    c['stage_s']=c.stage_ms/c.n/1000
    c['mean_h']=c.total_ms/c.n/3600000
    c['p95_h']=c.p95_ms/3600000
    c['writes']=c.slow_writes+c.fast_writes
    c['cache_pct']=100*(c.local+c.remote)/(c.local+c.remote+c.origin)
    save(c[['workers','slots','method','n','on_time','on_pct','writes','cache_pct','stage_s','mean_h','p95_h']],'ci')
    days['on_pct']=100*days.on_time/days.n
    days['stage_s']=days.stage_ms/days.n/1000
    days['mean_h']=days.total_ms/days.n/3600000
    out=[]
    for (v,k),t in days.groupby(['workers','slots']):
        for row in cp[(cp.workers==v)&(cp.slots==k)].to_dict('records'):
            a=t[t.method==row['new']].set_index('day').sort_index()
            b=t[t.method==row['reference']].set_index('day').sort_index()
            assert len(a)==20 and a.n.equals(b.n) and a.n.sum()==row['n']
            assert (a.on_time-b.on_time).sum()==row['net']==row['rescued']-row['harmed']
            row['days_won']=(a.on_time>b.on_time).sum()
            for col in ['on_pct','stage_s','mean_h']:
                paired(a[col]-b[col],col,row)
            out.append(row)
    save(pd.DataFrame(out),'ci_by_day')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main_panels()
    real()
    print('Verified and summarized both panels, the additional bandwidth tests and both external datasets')
