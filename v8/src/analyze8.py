"""Rebuild tables using only published per-stream scores and study protocol."""
import hashlib,json
from pathlib import Path
import numpy as np
import pandas as pd
from launch8 import grid
P=json.loads(Path('protocol.json').read_text())
R=Path('results')
T=R/'tables'
T.mkdir(exist_ok=True)
source_lock={}
panels=['pilot','main','cpu','parts','load','reuse','scale','sensitivity','time']
metrics=('on mc relative_cpu_pct base lookup extra pre kb foreground background write '
         'mean_ms p95_ms p99_ms jobs_per_s query_pct hit_pct join_pct '
         'us_job dec50_us dec95_us dec99_us decmean_us decision_late_pct tests_job '
         'plan_us_job admit_us_job refresh_us_job plan99_us repeat_pct same_window_pct '
         'tail_growth_ms drain_ms peak_cpu_ms peak_link_ms').split()
def save(a,name):
    a.to_csv(T/(name+'.csv'),index=False,float_format='%.9g')
def digest(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def read(panel):
    f=R/(panel+'.csv.gz')
    meta=json.loads((R/(panel+'_audit.json')).read_text())
    assert digest(f)==meta['sha256']
    if panel!='pilot':
        if not source_lock:source_lock.update(meta['sources'])
        assert source_lock==meta['sources']
        for name,v in source_lock.items():
            if name.startswith('bin/') and not name.startswith('bin/include/'):continue
            if name.startswith('bin/') and not Path(name).is_file():continue
            assert digest(name)==v,name
    d=pd.read_csv(f,dtype={'hash':str,'flag_check':str})
    configs=grid(panel)
    assert len(configs)==meta['inputs'] and len(d)==meta['rows']
    assert d.panel.eq(panel).all()
    check=pd.DataFrame([dict(**c,case=i,method=m,feedback=z)
          for i,(c,arms) in enumerate(configs) for m in arms for z in ([0,c['lag']] if c['lag'] else [0])])
    order=['case','method','feedback']
    assert check.sort_values(order).reset_index(drop=True).equals(d[check.columns].sort_values(order).reset_index(drop=True))
    assert (d.groupby('case')[['hash','n','requests','blocks','ind_mc']].nunique()==1).all().all()
    assert (d.queries*25==d.lookup_mc).all() and (d.peak_kb<=3600).all()
    assert (d.base_mc+d.extra_mc<=d.ind_mc).all() and (d.factor*(d.extra_mc+d.pre_mc)<=d.ind_mc).all()
    assert (d.on_time.between(0,d.n)).all()
    if panel!='time':
        target=d.loc[d.method.eq('eco')].set_index('case').on_time
        assert (d['case'].map(target)-d.on_time==d.rescued_by_eco-d.harmed_by_eco).all()
    for k in ['base','extra','pre','lookup']:
        d[k]=d[k+'_mc']/d.requests
    d['mc']=d.base+d.extra+d.pre+d.lookup
    d['relative_cpu_pct']=100*d.mc*d.requests/d.ind_mc
    d['on']=100*d.on_time/d.n
    d['foreground']=d.fg_kb/d.requests
    d['background']=d.bg_kb/d.requests
    d['kb']=d.foreground+d.background
    d['write']=d.writes_kb/d.requests
    d['tests_job']=d.tests/d.requests
    d['query_pct']=100*d.queries/d.blocks
    d['hit_pct']=100*d.hits/d.blocks
    d['join_pct']=100*d.joins/d.blocks
    d['decision_late_pct']=100*d.decision_late/d.decisions
    d['jobs_per_s']=d.on_time/576
    d.loc[d.method.isin('amadeo he he_direct zhu zhu_early dgma dgplus'.split()),
          ['plan_us_job','admit_us_job','refresh_us_job','plan99_us','tests_job']]=np.nan
    return d
def avg(d,cols):
    return d.groupby(cols+['method'],as_index=False)[metrics].mean()
def interval(x):
    a=np.array(x)
    ix=np.random.default_rng(P['bootstrap_seed']).integers(0,len(a),size=(P['bootstrap'],len(a)))
    return [float(k) for k in (a.mean(),*np.quantile(a[ix].mean(1),[.025,.975]))]
def paired(d,keys,against=None):
    out=[]
    for level,g in (d.groupby(keys) if keys else [((),d)]):
        if not isinstance(level,tuple):level=(level,)
        ref=g[g.method.eq('eco')].set_index('seed')
        for label,b in g.groupby('method'):
            if label=='eco' or (against and label not in against):continue
            assert len(ref)==len(b)
            b=b.set_index('seed')
            row=dict(zip(keys,level),baseline=label,seeds=ref.index.nunique(),
                     rescued=int(b.rescued_by_eco.sum()),harmed=int(b.harmed_by_eco.sum()),n=int(b.n.sum()))
            for k in ['on','mc','kb','write','us_job','p95_ms','dec99_us','tests_job','plan_us_job']:
                if b[k].isna().any():continue
                a=ref[k].groupby(level=0).mean()
                z=b[k].groupby(level=0).mean()
                row[k],row[k+'_lo'],row[k+'_hi']=interval(a-z)
                if z.mean()>0:row[k+'_pct']=100*(a.mean()/z.mean()-1)
            out.append(row)
    return pd.DataFrame(out)
def timed(d):
    # Each process is devoted to one arm and one multiplier. Both passes share the same input.
    assert d.groupby(['seed','bw','load']).hash.nunique().eq(1).all()
    base=d.query('feedback==0')
    assert base.groupby(['seed','bw','load','method']).flag_check.nunique().eq(1).all()
    save(avg(d,['lag','feedback']),'timing')
    save(avg(d,['lag','feedback','load','bw']),'timing_cells')
    rows=[]
    for (lag,m),g in d.groupby(['lag','method']):
        a=g[g.feedback==0].set_index('case')
        b=g[g.feedback!=0].set_index('case')
        delta=(b.on-a.on).groupby(a.seed).mean()
        diff,lo,hi=interval(delta)
        rows.append(dict(lag=lag,method=m,base=a.on.mean(),delayed=b.on.mean(),delta=diff,lo=lo,hi=hi,
                    worst_us=a.decmax_us.max(),peak_kib=g.rss_kib.max(),batches=a.decisions.sum(),
                    late=a.decision_late.sum(),avg_delay_us=b.replayed_us.sum()/b.decisions.sum()))
    save(pd.DataFrame(rows),'timing_effect')
def pareto(d):
    cells=avg(d,['load','bw','cpu'])
    names=['mc','kb','write']
    cells['efficient']=False
    for _,q in cells.groupby(['load','bw','cpu']):
        for i,r in q.iterrows():
            smaller=q[names].le(r[names]).all(axis=1)&(q.on>=r.on)
            strict=q[names].lt(r[names]).any(axis=1)|(q.on>r.on)
            cells.loc[i,'efficient']=not (smaller&strict).any()
    save(cells,'resource_frontier')
    rows=[]
    for (load,bw,method),q in cells.groupby(['load','bw','method']):
        for goal in [50,75,90,95,99]:
            x=q[q.on>=goal].sort_values(['mc','cpu'])
            rows.append(dict(load=load,bw=bw,method=method,goal=goal,
                lowest_observed_mc=x.mc.iloc[0] if len(x) else np.nan,
                speed_pct=x.cpu.iloc[0] if len(x) else np.nan))
    save(pd.DataFrame(rows),'cost_targets')
def regression():
    a=pd.read_csv(R/'regression.csv',dtype={'hash':str}).set_index('method')
    b=pd.read_csv('../v7/results/Main_scores.csv.gz',dtype={'hash':str}).query('seed==9600 and env=="burst_10_3600"').set_index('method').loc[a.index].drop(columns='us_job')
    pd.testing.assert_frame_equal(a[b.columns],b,check_exact=True)
def main():
    regression()
    for panel in panels:
        d=read(panel)
        print(panel,len(d))
        if panel=='time':
            timed(d)
            continue
        save(avg(d,[]),panel+'_methods')
        keys={'main':[],'cpu':['cpu'],'load':['intensity'],'reuse':['share'],
              'scale':['nodes','pieces'],'sensitivity':['ttl','cap','factor','tier']}.get(panel,[])
        save(avg(d,keys+['load','bw']),panel+'_cells')
        if keys:save(avg(d,keys),panel+'_levels')
        if panel=='main':
            save(avg(d,['bw']),'main_bw')
            save(paired(d,['load','bw'],['greedy','pace','none','switch']),'cell_diffs')
            save(paired(d,['bw'],['pace','greedy','none']),'bw_diffs')
            pairs=paired(d,[])
            save(pairs,'main_paired')
            z=pairs.set_index('baseline')
            gates=dict(pace_lower_pp=float(z.loc['pace','on_lo']),greedy_lower_pp=float(z.loc['greedy','on_lo']),
                 pace_noninferior=bool(z.loc['pace','on_lo']>-P['tolerance_pp']),
                 beats_greedy=bool(z.loc['greedy','on_lo']>0),
                 tail_ok=bool(1+z.loc['pace','p95_ms_pct']/100<=P['max_tail_ratio']),
                 cpu_decreases=bool(z.loc['pace','mc']<0))
            (T/'gates.json').write_text(json.dumps(gates,indent=2)+'\n')
        elif panel=='cpu':
            assert d.groupby(['load','seed','bw']).hash.nunique().eq(1).all()
            pareto(d)
        elif panel=='parts':
            save(paired(d,[]),'parts_paired')
        elif panel=='reuse':
            q=d[d.share==0]
            assert q[['hits','joins','extra_mc','repeat_pct']].eq(0).all().all()
        elif panel=='sensitivity':
            assert d.groupby(['seed','bw','tier']).hash.nunique().eq(1).all()
    ex=pd.read_csv(R/'exact.csv')
    assert (ex.group_on<=ex.best_on).all() and len(ex)==2000
    ex['match']=ex.group_on.eq(ex.best_on).astype(int)
    save(ex.groupby('mbps',as_index=False)[['n','wait_on','first_on','group_on','best_on','match']].sum(),'exact')
    print(gates)
if __name__=='__main__':main()
