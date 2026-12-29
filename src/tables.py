"""Summarize public paired seed records. Run from the project root without raw inputs."""
from pathlib import Path
import argparse
import json
import pandas as pd
import numpy as np

R=Path('results')
T=Path('results/tables')
G=['tag','env','method']
METRICS=['rate','mean_ms','p95_ms','cpu_mc','extra_pct','tx_kb_job','lookup_pct','hit_pct','writes_gb','copies','readers','cross_readers','joins','offers','accepted','us_per_job','replays_per_job','prop_offsite_pct']


def records(sub, name):
    files=sorted(Path('runs',sub).glob(name+'_*.csv'))
    assert len(files)==30
    return pd.concat([pd.read_csv(f,dtype={'hash':'str'},float_precision='round_trip') for f in files],ignore_index=True)


def write(df,name):
    df.to_csv(T/(name+'.csv'),index=False,float_format='%.9f')


def pack():
    import shutil
    R.mkdir(exist_ok=True)
    def save(df,name):
        df.to_csv(R/(name+'.csv.gz'),compression=dict(method='gzip',mtime=0),index=False)
    parts=[]; pairs=[]
    for tag in ['A4','H','B4','X','C','Y']:
        parts.append(records(tag,'methods').assign(tag=tag))
        pairs.append(records(tag,'pairs').assign(tag=tag))
    for tag,sub in [('B4','He'),('C','HeC')]:
        d=records(sub,'he_common').assign(tag=tag,env='B80')
        d['blocks']=d.n
        d['extra_mc']=0
        parts.append(d.rename(columns={'search_mc':'lookup_mc','merged':'joins'}))
    a=records('Zhu','zhu').assign(tag='A4',queries=0,lookup_mc=0)
    parts.append(a.rename(columns={'independent_mc':'mc','extra_n':'copies','merged':'joins'}))
    pairs.append(pd.read_csv('checks/shared.csv'))
    save(pd.concat(parts,ignore_index=True),'methods')
    save(pd.concat(pairs,ignore_index=True),'pairs')
    save(records('Zhu','native'),'zhu')
    save(pd.concat([records(tag,'he_native').assign(tag=tag) for tag in ['He','HeC']]),'he')
    save(pd.read_csv('runs/micro.csv'),'micro')
    for name in ['audit.json','dates.csv','streams.csv']:
        shutil.copyfile('checks/'+name,R/name)
    manifest={tag:json.loads(Path('runs',tag,'complete.json').read_text()) for tag in ['A','A4','B4','H','Zhu','He','X','C','HeC','Y']}
    (R/'runs.json').write_text(json.dumps(manifest,indent=2)+'\n')


def load(s):
    return pd.read_csv(R/(s+'.csv.gz'),dtype={'hash':'str'},float_precision='round_trip')


def ci(x):
    x=np.asarray(x,dtype='float64')
    assert len(x)>0 and np.all(np.isfinite(x))
    group=np.random.default_rng(400041).integers(len(x),size=(10000,len(x)))
    lo,hi=np.quantile(x[group].mean(axis=1),[.025,.975])
    return dict(units=len(x),diff=x.mean(),lo=lo,hi=hi,higher=int((x>0).sum()),equal=int((x==0).sum()),lower=int((x<0).sum()))


def delivery():
    m=load('methods');p=load('pairs')
    assert not m.duplicated(G+['seed']).any()
    assert (m.groupby(['tag','seed','env'])[['n','hash']].nunique()==1).all().all()
    assert m.groupby(G).size().eq(30).all()
    m['rate']=100*m.on_time/m.n
    m['cpu_mc']=(m.base_mc+m.extra_mc+m.lookup_mc)/m.n
    m['extra_pct']=100*m.extra_mc/m.mc
    m['tx_kb_job']=m.tx_kb/m.n
    m['lookup_pct']=100*m.queries/m.blocks
    m['hit_pct']=100*m.hits/m.blocks
    m['writes_gb']=m.write_kb/1e6
    m['us_per_job']=m.mean_us*m.epochs/m.n
    m['replays_per_job']=m.tests/m.n
    m['prop_offsite_pct']=m.prop_offsite*100/m.n
    g=m.groupby(G)
    out=g[['n','on_time']].sum().join(g[METRICS].mean()).reset_index()
    write(out,'methods')
    bydate=pd.read_csv(R/'dates.csv')
    allx=m[m.tag.isin(['X','Y'])].merge(bydate,on='seed',validate='many_to_one')
    assert len(allx)==60*2*13
    write(allx[['date','workday','tag','env','seed','method','n','on_time','rate','mean_ms','cpu_mc']],'days')
    rt=allx.groupby(G+['workday']).agg(days=('date','size'),rate=('rate','mean'),mean_ms=('mean_ms','mean'))
    write(rt.reset_index(),'daytypes')
    rows=[]
    pairs={(t,e,u,v):r.set_index('seed').sort_index() for (t,e,u,v),r in p.groupby(['tag','env','new','reference'])}
    for (t,e),z in m.groupby(['tag','env']):
        methods={k:df.set_index('seed').sort_index() for k,df in z.groupby('method')}
        for u in ('async_full','full','async_open','gate','merge'):
            if u not in methods: continue
            a=methods[u]
            for v,b in methods.items():
                if u==v: continue
                row=dict(tag=t,env=e,new=u,reference=v,rate=a.rate.mean(),base=b.rate.mean(),**ci(a.rate-b.rate))
                row['net']=int((a.on_time-b.on_time).sum())
                for key in ('mean_ms','p95_ms','cpu_mc','tx_kb_job'):
                    row['delta_'+key]=(a[key]-b[key]).mean()
                for x,y,sign in [(u,v,1),(v,u,-1)]:
                    if (t,e,x,y) in pairs:
                        c=pairs[t,e,x,y]
                        assert (c.net*sign==a.on_time-b.on_time).all()
                        assert (c.n==a.n).all() and (c.rescued-c.harmed==c.net).all()
                        row['rescued']=c['rescued' if sign==1 else 'harmed'].sum()
                        row['harmed']=c['harmed' if sign==1 else 'rescued'].sum()
                        break
                rows.append(row)
    write(pd.DataFrame(rows),'paired')


def native():
    z=load('zhu');h=load('he')
    assert len(z)==30*56 and len(h)==60*6
    z['total_cpu']=z.cpu_seconds+z.refresh_seconds
    write(z.groupby(['env','method'])[['total_cost','delay_cost','cache_cost','mean_ms','hit_pct','cpu_seconds','refresh_seconds','total_cpu','used_pct','scaled_calls','mean_us']].mean().reset_index(),'zhu')
    # Never substitute conditional stable-slot averages for the full objective.
    q=h.groupby(['tag','method'])
    write(q.agg(runs=('seed','size'),stable_runs=('true_J_s','count'),true_unstable_slots=('true_unstable','sum'),
                estimated_unstable_slots=('unstable','sum'),J_est=('J_s','mean'),U=('U','mean'),writes_gb_frame=('writes_GB','mean'),
                D_only_stable_runs=('true_D_s','mean'),J_only_stable_runs=('true_J_s','mean')).reset_index(),'he')
    rows=[]
    for data,group,candidate,key,criteria in [(z,'env','core_vare_pre','Zhu',['total_cost','mean_ms','total_cpu']),
               (h,'tag','prop','He',['J_s','true_J_s','true_D_s','writes_GB'])]:
        for id,g in data.groupby(group):
            for met in criteria:
                tab=g.pivot(index='seed',columns='method',values=met)
                assert len(tab)==30
                for other in sorted(set(tab.columns)-{candidate}):
                    two=tab[[candidate,other]].dropna()
                    if two.empty: continue
                    a,b=two[candidate],two[other]
                    rows.append(dict(paper=key,env=id,metric=met,new=candidate,reference=other,mean=a.mean(),base=b.mean(),**ci(a-b)))
    write(pd.DataFrame(rows),'native_paired')
    x=load('micro')
    assert len(x)==1000 and (x.group_on<=x.best_on).all()
    out=[]
    for speed,a in [('all',x)]+list(x.groupby('mbps')):
        ok=a.best_on>a.wait_on
        out.append(dict(mbps=speed,cases=len(a),n=a.n.sum(),wait=a.wait_on.sum(),first=a.first_on.sum(),group=a.group_on.sum(),
                 upper=a.best_on.sum(),matched=(a.group_on==a.best_on).sum(),improvable=ok.sum(),
                 matched_improvable=((a.group_on==a.best_on)&ok).sum(),best_gap=(a.best_on-a.group_on).max(),
                 saved_mc=(a.first_extra_mc-a.group_extra_mc).sum(),plans=a.plans.sum()))
    write(pd.DataFrame(out),'micro')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack',action='store_true',help='build public seed records after private audit')
    if parser.parse_args().pack: pack()
    T.mkdir(parents=True,exist_ok=True)
    delivery()
    native()
    print('Summary tables verified')
