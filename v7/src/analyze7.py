"""Offline analysis, preserving the seed as the unit of resampling."""
from pathlib import Path
import json,math
import numpy as np
import pandas as pd
from audit7 import validate, SCORES, PAIRS
R=Path('results')
T=R/'tables'
config=json.loads(Path('protocol.json').read_text())
primary=config['primary']
methods=config['methods']
panels=[x for x in config['suites'] if x!='Pilot']
axis=['seed','env']
stats='on_pct mean_ms p95_ms p99_ms cpu_mc wire_kb write_kb query_pct hit_pct merge_pct extra_pct fg_per_job bg_per_job direct_ms us_job'.split()
boot=np.random.default_rng(config['inference']['seed']).integers(0,30,size=(config['inference']['bootstrap'],30))

def save(data,name):
    T.mkdir(exist_ok=True,parents=True)
    data.to_csv(T/(name+'.csv'),index=False,float_format='%.9f',lineterminator='\n')

def read(panel):
    spec=config['suites'][panel]
    s=pd.read_csv(R/f'{panel}_scores.csv.gz',dtype={'hash':str})
    p=pd.read_csv(R/f'{panel}_pairs.csv.gz')
    a=json.loads((R/f'{panel}_audit.json').read_text())
    assert list(s)==SCORES and list(p)==PAIRS
    assert not s.duplicated(axis+['method']).any()
    assert not p.duplicated(axis+['new','reference']).any()
    assert a['stage']==panel and a['methods']==methods
    assert a['arms']==len(s) and a['mask_pairs']==len(p)
    assert set(s.seed)==set(range(*spec['range'])) and set(s.method)==set(methods)
    assert s.groupby(axis).size().eq(len(methods)).all()
    assert p.groupby(axis).size().eq(math.comb(len(methods),2)).all()
    assert set(s.env)=={f'{l}_{b}_{c}' for l in spec['requests'] for b in spec['mbps'] for c in spec['caps']}
    assert s.groupby(['method','env']).size().eq(len(range(*spec['range']))).all()
    for row in s.to_dict('records'):
        l,b,c=row['env'].split('_')
        validate(row,row['env'],row['seed'],spec['requests'][l],int(b),int(c))
    assert (p.net==p.rescued-p.harmed).all()
    assert (p.rescued+p.harmed<=p.n).all() and (p[['rescued','harmed']]>=0).all().all()
    idx={m:i for i,m in enumerate(methods)}
    assert (p.new.map(idx)>p.reference.map(idx)).all()
    for col in ['new','reference']:
        p=p.merge(s[axis+['method','on_time','n']].rename(columns={'method':col,'on_time':'met_'+col}),
                  on=axis+['n',col],how='left',validate='many_to_one')
    assert (p.net==p.met_new-p.met_reference).all()
    assert (p.rescued<=p.met_new).all() and (p.harmed<=p.met_reference).all()
    assert (p.rescued+p.met_reference<=p.n).all()
    assert s.n.sum()==a['flags'] and p.n.sum()==a['paired_tasks']
    s[['load','mbps','cap']]=s.env.str.split('_',expand=True)
    s[['mbps','cap']]=s[['mbps','cap']].astype(int)
    assert s.groupby(['load','seed'])['hash'].nunique().eq(1).all()
    s['on_pct']=100*s.on_time/s.n
    s['cpu_mc']=(s.base_mc+s.extra_mc+s.pre_mc+s.lookup_mc)/s.requests
    s['wire_kb']=(s.fg_kb+s.bg_kb)/s.requests
    s['write_kb']=s.writes_kb/s.requests
    s['query_pct']=100*s.queries/s.blocks
    s['hit_pct']=100*s.hits/s.blocks
    s['merge_pct']=100*s.joins/s.blocks
    s['extra_pct']=100*(s.extra_mc+s.pre_mc)/s.ind_mc
    s['fg_per_job']=s.fg_kb/s.requests
    s['bg_per_job']=s.bg_kb/s.requests
    s['direct_ms']=s.direct_us/(1000*s.requests)
    assert np.isfinite(s[stats].to_numpy()).all()
    return s,p

def effect(x,y,B):
    d=(x-y).to_numpy()
    assert len(d)==30
    r={'wins':int((d[:,0]>0).sum()),'losses':int((d[:,0]<0).sum())}
    n=r['wins']+r['losses']
    r['ties']=30-n
    r['p']=min(1.,sum(math.comb(n,i) for i in range(min(r['wins'],r['losses'])+1))*2/2**n)
    r['on_pp']=d[:,0].mean()
    r['on_lo'],r['on_hi']=np.quantile(d[B,0].mean(axis=1),[.025,.975])
    for k,v in zip(stats[1:],d.mean(axis=0)[1:]):r[k]=v
    return r

def holm(d,mask):
    ix=d.loc[mask,'p'].sort_values(kind='stable').index
    d.loc[ix,'holm_p']=(d.loc[ix,'p']*np.arange(len(ix),0,-1)).cummax().clip(upper=1)

def compare(s,p,panel):
    tests=[(primary,m) for m in methods if m!=primary]
    tests+= [('he_direct','he'),('zhu_early','zhu'),('zhu','zhu_nopre')]
    out=[]
    # All environments have the same 30 seeds. Average per seed first.
    for e in ['overall']+sorted(s.env.unique()):
        t=s if e=='overall' else s[s.env==e]
        pairs=p if e=='overall' else p[p.env==e]
        z=t.groupby(['method','seed'])[stats].mean()
        counts=pairs.groupby(['new','reference'])[['n','rescued','harmed']].sum()
        for new,ref in tests:
            positive=methods.index(new)>methods.index(ref)
            n,plus,minus=counts.loc[(new,ref) if positive else (ref,new)]
            if not positive:plus,minus=minus,plus
            r=effect(z.loc[new],z.loc[ref],boot)
            if e!='overall':assert abs(100*(plus-minus)/n-r['on_pp'])<1e-9
            out.append(dict(panel=panel,env=e,new=new,reference=ref,n=n,rescued=plus,harmed=minus,net=plus-minus,**r))
    d=pd.DataFrame(out)
    d['holm_p']=np.nan
    for aggregate in [True,False]:
        holm(d,(d.env.eq('overall')==aggregate)&d.new.eq(primary)&d.reference.isin(config['comparisons']))
    return d

def main():
    chunks=[];results=[];diag=[]
    for panel in panels:
        s,p=read(panel)
        results.append(compare(s,p,panel))
        s['panel']=panel
        chunks.append(s)
        for m in ['he','zhu','he_direct','zhu_early']:
            t=s[s.method==m]
            r={'panel':panel,'method':m,'streams':len(t)}
            for k in 'he_am he_steps he_moves he_unstable pre_count dp_calls dp_scaled offsite'.split():
                r[k]=int(t[k].sum());r[k+'_active']=int((t[k]>0).sum())
            diag.append(r)
    df=pd.concat(chunks,ignore_index=True)
    # Cross-panel budget repeat: same jobs, bit-for-bit identical control
    # aggregates. Raw outcome comparison is performed separately at source.
    b=df[df.panel.isin(['Main','Budget'])]
    assert b.groupby(['seed','load'])['hash'].nunique().eq(1).all()
    u=b[b.method.isin(['off','merge','local'])]
    assert u.groupby(['seed','load','mbps','method'])[['on_time','mean_ms','p95_ms','p99_ms','fg_kb','base_mc']].nunique().eq(1).all().all()
    # A necessary condition for all transmitted bytes to fit between
    # first and last frame boundaries, even with ten perfectly balanced links.
    df['offered_pct']=100*(df.fg_us+df.bg_us)/(10*624*1e6)
    df['exceeds']=df.offered_pct>100
    save(df.groupby(['panel','load','mbps','cap','method']).agg(
        streams=('exceeds','size'),over=('exceeds','sum'),
        traffic_pct=('offered_pct','mean'),p95_median_ms=('p95_ms','median')).reset_index(),'pressure')
    save(df.groupby(['panel','env','load','mbps','cap','method'])[stats].mean().reset_index(),'scenarios')
    save(df.groupby(['panel','mbps','cap','method'])[stats].mean().reset_index(),'bandwidth')
    save(df.groupby(['panel','method'])[stats].mean().reset_index(),'summary')
    save(df.groupby(['panel','load','cap','method'])[stats].mean().reset_index(),'workload')
    save(pd.concat(results,ignore_index=True),'paired')
    save(pd.DataFrame(diag),'mechanisms')
    # Repeated-budget panel, restrict the main panel to the very same inputs.
    common=df[df.panel.isin(['Main','Budget'])&df.load.isin(config['suites']['Budget']['requests'])&df.mbps.isin(config['suites']['Budget']['mbps'])]
    assert common.groupby(['seed','method','mbps','load']).cap.nunique().eq(3).all()
    save(common.groupby(['cap','method'])[stats].mean().reset_index(),'write_caps')
    print('Validated',len(df),'strategy runs and',len(results),'panels.')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run with assertions')
    main()
