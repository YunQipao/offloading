"""Paired public analysis. No input traces or external APIs required."""
from pathlib import Path
import numpy as np
import pandas as pd
import json,math

R=Path('results')
T=R/'tables'
cfg=json.loads(Path('protocol.json').read_text())
stat=cfg['inference']
cfg['Stress']=json.loads(Path('stress.json').read_text())
def save(d,name):
    T.mkdir(exist_ok=True,parents=True)
    d.to_csv(T/(name+'.csv'),index=False,float_format='%.10f',lineterminator='\n')

def interval(r,fields,cols):
    n=len(fields)
    ix=np.random.default_rng(stat['random_state']).integers(0,n,size=(stat['paired_draws'],n))
    for col in cols:
        z=fields[col].to_numpy(dtype='float64')
        assert np.isfinite(z).all()
        lo,hi=np.quantile(z[ix].mean(axis=1),[.025,.975])
        r.update({col:z.mean(),col+'_lo':lo,col+'_hi':hi})

def panels(panel):
    group=['seed','env']
    key=group+['method']
    s=pd.read_csv(R/(panel+'_scores.csv.gz'),dtype={'hash':str})
    p=pd.read_csv(R/(panel+'_pairs.csv.gz'))
    check=json.loads((R/(panel+'_audit.json')).read_text())
    assert len(s)==check['arms'] and len(p)==check['mask_pairs']
    assert not s.duplicated(key).any() and not p.duplicated(group+['new','reference']).any()
    assert (s.groupby(group)[['hash','n','blocks','ind_mc']].nunique()==1).all().all()
    assert s.on_time.between(0,s.n).all() and (s.lookup_mc==25*s.queries).all()
    assert (5*s.extra_mc<=s.ind_mc).all() and (s.hits<=s.queries).all()
    assert s.groupby(['method','env']).size().eq(30).all()
    assert sorted(s.seed.unique())==list(range(9400,9430) if panel=='Confirm' else range(9300,9330) if panel=='Extra' else range(*cfg[panel]['range']))
    for name in ['new','reference']:
        p=p.merge(s[key+['n','on_time']].rename(columns={'method':name,'on_time':'met_'+name}),on=group+['n',name],how='left',validate='many_to_one')
    assert (p.net==p.met_new-p.met_reference).all() and (p.net==p.rescued-p.harmed).all()
    s['on_pct']=100*s.on_time/s.n
    s['cpu_mc']=(s.base_mc+s.extra_mc+s.lookup_mc)/s.n
    s['extra_pct']=100*s.extra_mc/s.ind_mc
    s['fg_mb']=s.tx_kb/1000
    s['hit_pct']=100*s.hits/s.blocks
    s['query_pct']=100*s.queries/s.blocks
    cols='on_pct mean_ms p95_ms copies extra_pct cpu_mc fg_mb hit_pct query_pct us_job'.split()
    metrics=['on_pct','p95_ms','copies','cpu_mc']
    if panel!='Guard':
        net=pd.read_csv(R/(panel+'_net.csv.gz'),dtype={'hash':str})
        s=s.merge(net,on=key+['hash'],validate='one_to_one',how='left')
        assert s.mbps.notna().all() and (s.mbps==s.env.str.rsplit('_',n=1).str[-1].astype(int)).all()
        assert (s.fast_kb+s.slow_kb==s.write_kb).all() and (s.peak_kb<=3600).all()
        assert (s.bg_kb==s.delivered_kb).all() and (s.slow_kb<=s.bg_kb).all()
        assert (s.all_tx_kb>=s.tx_kb).all() and (s.direct_wait_us<=s.bg_us).all()
        for kb,us in [('bg_kb','bg_us'),('all_tx_kb','fg_us')]:
            # Every nonempty reservation is >=1 kB. Rounded up by <1 us each.
            assert (s[us]*s.mbps-s[kb]*8000).between(0,s[kb]*(s.mbps-1)).all()
            exact=(8000%s.mbps==0)
            assert (s.loc[exact,us]*s.loc[exact,'mbps']==8000*s.loc[exact,kb]).all()
        upper=np.where(s.method.eq('rank_fifo'),3600,np.where(s.method.str.endswith('_fifo'),288,32))
        assert (s.peak_wait_us*s.mbps<=upper*8000+s.mbps-1).all()
        limited=s[s.method.isin(['budget','gate_budget','switch_budget'])|s.method.str.startswith('pc_')]
        assert (limited.fast_kb+limited.bg_kb<=26*10*288).all()
        assert (s.loc[s.method=='dual','rerouted']==0).all()
        s['write_mb']=s.write_kb/1000
        s['fast_mb']=s.fast_kb/1000
        s['bg_mb']=s.bg_kb/1000
        s['all_fg_mb']=s.all_tx_kb/1000
        s['wire_mb']=s.all_fg_mb+s.bg_mb
        s['direct_s']=s.direct_wait_us/1e6
        s['peak_ms']=s.peak_wait_us/1000
        cols+='write_mb fast_mb bg_mb all_fg_mb wire_mb direct_s peak_ms deferred rerouted short_share'.split()
        metrics+=['write_mb','wire_mb','direct_s']
        tests=[('joint',x) for x in ('off','slow','lru','fast','fixed','dual_fifo','dual','cpu','open','first','merge','budget')]
        tests+=[('slow','slow_fifo'),('rank','rank_fifo'),('budget','slow'),('budget','fast')]
        if panel=='Extra':
            s['bypass_pct']=100*s.bypass/(s.n*26/24)
            cols+=['bypass_pct','preview_tests']
            tests=[('gate',x) for x in ['joint','off','sync','fast','fixed','lru','gate_fast','gate_fixed','gate_lru','gate_budget']]
            tests += [('sync','joint'),('gate_budget','budget'),('gate_budget','off'),('gate_budget','joint'),('gate_budget','gate_fast')]
        if panel in ('Confirm','Stress'):
            s['bypass_pct']=100*s.bypass/(s.n*26/24)
            s['sync_pct']=100*s.synced/(s.n*26/24)
            cols+=['bypass_pct','sync_pct','preview_tests']
            tests=[('switch',x) for x in ['joint','off','gate','budget','switch_fixed','switch_fast','switch_budget']]
            tests+=[('switch_budget',x) for x in ['budget','off','joint','gate','switch_fast','switch_fixed']]
        if panel=='Stress':
            tests=[('pace',x) for x in ('switch','joint','off','pc_dual')]
            tests+=[('pc_dual',x) for x in cfg['Stress']['equal_cap_comparisons']+['off']]
            assert set(s.method)==set(cfg['Stress']['methods'])
            assert (s.bypass<=s.synced).all() and (s.synced*24<=s.n*26).all()
            assert (s.loc[s.method.isin(['pc_fast','pc_lru']),'bg_kb']==0).all()
    else:
        tests=[('v6',x) for x in ('cpu','open','search','post','old','new','first','merge')]+[('search','open')]
    save(s.groupby(['env','method'])[cols].mean().reset_index(),panel+'_means')
    out=[]
    for e,t in s.groupby('env'):
        if e in ('g_conflict','g_clear'):continue
        for new,ref in tests:
            a=t[t.method==new].set_index('seed').sort_index()
            b=t[t.method==ref].set_index('seed').sort_index()
            assert len(a)==30 and a.index.equals(b.index)
            use=p[(p.env==e)&(p.new==new)&(p.reference==ref)]
            if use.empty:
                use=p[(p.env==e)&(p.new==ref)&(p.reference==new)].rename(columns={'rescued':'harmed','harmed':'rescued'})
            assert len(use)==30
            row=dict(env=e,new=new,reference=ref,n=use.n.sum(),rescued=use.rescued.sum(),
                     harmed=use.harmed.sum(),net=use.rescued.sum()-use.harmed.sum(),wins=(a.on_time>b.on_time).sum())
            interval(row,a[metrics]-b[metrics],metrics)
            out.append(row)
    save(pd.DataFrame(out),panel+'_pairs')
    # Post-hoc direction check on the originally named main comparison.
    primary=cfg[panel]['primary'] if panel in cfg else (['gate','joint'] if panel=='Extra' else ['switch','joint'])
    signs=[]
    for e,t in s.groupby('env'):
        if e in ('g_conflict','g_clear'):continue
        data=t.pivot(index='seed',columns='method',values='on_time')
        z=data[primary[0]]-data[primary[1]]
        m,w=int((z!=0).sum()),int((z>0).sum())
        prob=min(1.,2*sum(math.comb(m,j) for j in range(min(w,m-w)+1))/2**m)
        signs.append(dict(env=e,new=primary[0],reference=primary[1],wins=w,losses=m-w,ties=len(z)-m,p=prob))
    test=pd.DataFrame(signs).sort_values('p',kind='stable')
    test['holm_p']=(test.p*np.arange(len(test),0,-1)).cummax().clip(upper=1)
    save(test.sort_values('env'),panel+'_directions')

def sql():
    s=pd.read_csv(R/'sql.csv')
    source=pd.read_csv(R/'sql_audit.csv')
    assert len(s)==496 and len(source)==31
    assert s.groupby(['split','instance_id','capacity']).method.nunique().eq(8).all()
    assert not s.duplicated(['split','instance_id','capacity','method']).any()
    assert (s.max_fill<=s.capacity).all() and (s.writes==s.slow_writes+s.fast_writes).all()
    assert (s.covered<=s.policy_ceiling).all() and (s.policy_ceiling<=s.ready).all()
    for k in ('valid','ready','cached','requests'):
        joined=s.merge(source,on=['split','instance_id'],validate='many_to_one',how='left')
        assert (joined[k+'_x']==joined[k+'_y']).all()
    sums=s.groupby(['split','capacity','method'])['requests cached valid ready covered writes fast_writes slow_writes same_30min max_frame_hits max_repeat_hits'.split()].sum().reset_index()
    sums['pct']=100*sums.covered/sums.valid
    sums['pct_all_cached']=100*sums.covered/sums.cached
    save(sums,'sql_totals')
    # Influence of each complete serverless cluster, including zero-hit clusters.
    u=s[s.split=='holdout'].copy()
    for k in ['valid','covered','writes']:
        u['without_'+k]=u.groupby(['capacity','method'])[k].transform('sum')-u[k]
    u['without_pct']=100*u.without_covered/u.without_valid
    save(u[['instance_id','capacity','method','valid','without_valid','without_covered','without_pct','without_writes']],'sql_omit')
    rows=[]
    for (name,cap),g in s.groupby(['split','capacity']):
        for ref in ['lru2','fast','lru','fixed','cap','hybrid2']:
            a=g[g.method=='dual'].set_index('instance_id').sort_index()
            b=g[g.method==ref].set_index('instance_id').sort_index()
            assert a.index.equals(b.index) and a.valid.equals(b.valid)
            m=a.valid>0
            d=pd.DataFrame({'cov_pp':100*(a.covered-b.covered)/a.valid,'writes':a.writes-b.writes})
            r=dict(split=name,capacity=cap,reference=ref,nonzero=int(m.sum()),
                   wins=(a.covered>b.covered).sum(),losses=(a.covered<b.covered).sum())
            interval(r,d[m],['cov_pp']);interval(r,d,['writes']);rows.append(r)
    save(pd.DataFrame(rows),'sql_instances')

def fire():
    s=pd.read_csv(R/'fire.csv');d=pd.read_csv(R/'fire_days.csv')
    p=pd.read_csv(R/'fire_pairs.csv');summary=json.loads((R/'fire_observed.json').read_text())
    assert (len(s),len(d),len(p))==(40,40*summary['replay_days'],180)
    assert (s.n==summary['selected']).all() and (s.local+s.remote+s.origin==summary['refs']).all()
    for t in (s,d):
        assert (t.total_ms==t.queue_ms+t.stage_ms+t.cpu_ms).all()
        assert (t.stage_ms==t.fg_ms+t.fg_wait_ms+t.lookup_ms).all()
        assert (t.fg_ms==4000*t.origin+1000*t.remote).all()
        assert (t.slow_writes+t.bg_expired+t.bg_redundant==t.bg_count).all()
        t['on_pct']=100*t.on_time/t.n
        t['mean_h']=t.total_ms/t.n/3600000
        t['p95_h']=t.p95_ms/3600000
        t['writes']=t.fast_writes+t.slow_writes
        t['fg_wait_s']=t.fg_wait_ms/t.n/1000
        t['bg_s']=t.bg_ms/1000
        t['direct_s']=t.bg_residual_ms/1000
        t['stage_s']=t.stage_ms/t.n/1000
    save(s['workers slots method n on_time on_pct writes mean_h p95_h stage_s fg_wait_s bg_s direct_s'.split()],'fire')
    idx=['workers','slots','method']
    for k in ['n','on_time','writes','fg_ms','bg_ms','queue_ms','total_ms']:
        assert s.set_index(idx)[k].sort_index().equals(d.groupby(idx)[k].sum().sort_index())
    out=[]
    for row in p.to_dict('records'):
        t=d[(d.workers==row['workers'])&(d.slots==row['slots'])]
        a=t[t.method==row['new']].set_index('day').sort_index()
        b=t[t.method==row['reference']].set_index('day').sort_index()
        assert a.n.equals(b.n) and (a.on_time-b.on_time).sum()==row['net']==row['rescued']-row['harmed']
        row['day_wins']=(a.on_time>b.on_time).sum()
        interval(row,a.drop(columns='method')-b.drop(columns='method'),['on_pct','stage_s','fg_wait_s','writes'])
        out.append(row)
    save(pd.DataFrame(out),'fire_pairs')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    for name in ['Guard','Joint','Extra','Confirm','Stress']:panels(name)
    sql();fire()
    print('Simulation and production tables verified and recomputed')
