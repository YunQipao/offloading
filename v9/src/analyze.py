"""Regenerate all v9 simulation tables from the exported paired records."""
from pathlib import Path
import json,sys
import pandas as pd
import numpy as np
from run import P,specs,digest
R=Path('results')
T=R/'tables'
T.mkdir(exist_ok=True)
panels=['pilot','main','gate','cache','shift','time','second','transfer']
fields='on reject delivered_s mc mc_base mc_extra mc_lookup kb up_kb down_kb bg_kb write_kb hit_pct join_pct us batch_us p50_us p99_us p95_ms jain worst trials group_pct port_pct'.split()
def load(panel):
    f=R/(panel+'.csv.gz')
    audit=json.loads((R/(panel+'.json')).read_text())
    for name,sha in audit.get('sources',audit).items():
        if name.startswith('bin/'):continue
        assert digest(name)==sha,name
    a=pd.read_csv(f,dtype={'hash':str,'check':str})
    if 'sources' in audit:
        assert audit['sha256']==digest(f)
        assert len(a)==audit['rows']
        items=list(specs(panel));assert len(items)==audit['cases']
        assert sum(a.query('lag==0 and arm=="direct"').n)==audit['inputs']
        assert a.groupby('case').hash.nunique().eq(1).all()
        for k in ['adaptive','joint']:
            sub=a[a.arm.eq(k)]
            if not len(sub):continue
            z=a.merge(sub[['case','lag','good']],on=['case','lag'],suffixes=['','_ref'])
            assert len(z)==len(a) and (z.good_ref-z.good==z['won_'+k]-z['lost_'+k]).all()
        expected=[[*j[:6],(j[6]+2)*15,r,lag] for j in items for r in j[-1] for lag in ([0,j[7]] if j[7] else [0])]
        assert sorted(expected)==sorted(a[['seed','bw','rate','share','input','tier','ticks','arm','lag']].values.tolist())
    else:
        assert len(a)==(3240 if panel=='second' else 320)
        assert a.groupby(['seed','bw','rate']).hash.nunique().eq(1).all()
        assert a.groupby(['seed','bw','rate']).arm.nunique().eq(9 if panel=='second' else 4).all()
    assert (a.extra*5<=a.ind).all() and (a.base+a.extra<=a.ind).all()
    assert (a.good+a.rejected<=a.n).all()
    gated=~a.arm.str.contains('_keep')
    assert (a.loc[gated,'good']+a.loc[gated,'rejected']==a.loc[gated,'n']).all()
    assert not a.loc[~gated,'rejected'].sum()
    if panel=='shift':
        assert not a[a.share.eq(0)][['extra','hits','joins','bg']].to_numpy().any()
    if panel=='time':
        assert a.query('lag==0').groupby(['seed','rate','bw','arm']).check.nunique().eq(1).all()
    if panel=='cache':
        assert not a[a.arm.str.endswith('_off')][['bg','hits','lookup','write']].to_numpy().any()
    a['on']=100*a.good/a.n
    a['reject']=100*a.rejected/a.n
    a['delivered_s']=a.good/((a.ticks-30)*.4)
    for k in ['base','extra','lookup']:a['mc_'+k]=a[k]/(200*a['all'])
    a['mc']=a.mc_base+a.mc_extra+a.mc_lookup
    for k in ['up','down','bg','write']:a[k+'_kb']=a[k]/(1000*a['all'])
    a['kb']=a.up_kb+a.down_kb+a.bg_kb
    a['hit_pct']=100*a.hits/a.blocks;a['join_pct']=100*a.joins/a.blocks
    a['us']=a.plan_ns/a['all']/1e3;a['batch_us']=a.plan_ns/a.batches/1e3
    a['p50_us']=a.d50/1e3;a['p99_us']=a.d99/1e3
    a['p95_ms']=a.p95_us.mask(a.p95_us.lt(0))/1e3
    a['trials']=a.tests/a.batches
    a['group_pct']=100*a.groups/a.batches;a['port_pct']=100*a.ports/a.batches
    return a
def write(a,k):a.to_csv(T/(k+'.csv'),index=False,float_format='%.10g')
def boot(x):
    x=np.asarray(x)
    rng=np.random.default_rng(P['bootstrap_seed'])
    ix=rng.integers(0,len(x),size=(P['draws'],len(x)))
    return np.quantile(x[ix].mean(axis=1),[.025,.975])
def paired(a,reference='direct',keys=(),methods=()):
    z=[]
    for group,d in (a.groupby(list(keys)) if keys else [((),a)]):
        if not isinstance(group,tuple):group=(group,)
        base=d[d.arm.eq(reference)].groupby('seed')[fields].mean()
        assert len(base)>1
        for name,h in d.groupby('arm'):
            if name==reference or (methods and name not in methods):continue
            m=h.groupby('seed')[fields].mean()
            assert base.index.equals(m.index)
            row=dict(zip(keys,group),method=name,ref=reference,seeds=len(m))
            for k in ['on','mc','kb','us','p95_ms','worst','batch_us']:
                diff=m[k]-base[k];row[k]=diff.mean()
                row[k+'_lo'],row[k+'_hi']=boot(diff)
                row[k+'_pct']=(m[k].mean()/base[k].mean()-1)*100 if base[k].mean() else np.nan
            z.append(row)
    return pd.DataFrame(z)
def table(panel):
    a=load(panel)
    keys=['rate','bw']
    if panel=='shift':keys+=['share','input','tier']
    if panel=='time':keys+=['lag']
    def means(k):return a.groupby(k+['arm'],as_index=False)[fields].mean()
    write(means(keys),panel+'_cells')
    write(means(['lag'] if panel=='time' else []),panel+'_means')
    if panel=='time':
        write(paired(a,keys=['lag']),panel+'_diff')
        return
    write(paired(a),panel+'_diff')
    if panel=='second':
        write(paired(a,'quick'),panel+'_quick')
        write(paired(a,'adaptive'),panel+'_ar')
    if panel=='main':
        write(means(['bw']),'bandwidth')
        write(paired(a,keys=['bw']),'bandwidth_diff')
        write(paired(a,keys=keys,methods=['adaptive','group','port','joint','fit2']),'cell_diff')
        write(paired(a,'adaptive'),'main_vs_ar')
        write(a.groupby('arm',as_index=False)[['n','good','batches','ports','groups','won_adaptive','lost_adaptive']].sum(),'counts')
        row=paired(a,methods=['adaptive']).iloc[0]
        info=dict(gain_pp=row.on,lower=row.on_lo,upper=row.on_hi,per_job_cost_ratio=1+row.us_pct/100,
            per_batch_cost_ratio=1+row.batch_us_pct/100,pass_gain=bool(row.on>=.5),pass_cost=bool(row.us_pct<=50))
        (T/'primary.json').write_text(json.dumps(info,indent=2)+'\n')
    if panel=='gate':
        write(paired(a,'adaptive_keep',keys=keys,methods=['adaptive']),'gate_diff_admit')
    if panel=='shift':
        write(means(keys[2:]),'shift_levels')
    print(panel,len(a))
if __name__=='__main__':
    for k in panels:table(k)
