"""Verify and summarize paired experiments. No server access or retraining."""
from pathlib import Path
import pandas as pd, numpy as np, sys
R=Path('results')
D=R/'tables'
D.mkdir(exist_ok=True)
def save(data,file):
    data.to_csv(D/(file+'.csv'),index=False,float_format='%.10g')
def compare(tag,d,metrics,cols=(),refs=('direct',)):
    for suffix,keys in [('',[]),('_cells',list(cols))]:
        if suffix and not keys:continue
        g=d.groupby(keys+['arm'],as_index=False)[metrics].mean()
        save(g,tag+suffix)
        if not suffix:print(tag,'\n',g.round(4).to_string(index=False))
        rows=[]
        for cell,x in (d.groupby(keys) if keys else [((),d)]):
            for ref in refs:
                diff=x.groupby(['arm','seed'])[metrics].mean()
                for arm in sorted(set(x.arm)-{ref}):
                    a=diff.loc[arm]-diff.loc[ref]
                    assert not a.isna().any().any()
                    n=len(a)
                    if n<2:continue
                    rec=dict(zip(keys,cell if isinstance(cell,tuple) else [cell]))
                    rec.update(arm=arm,ref=ref,seeds=n)
                    ix=np.random.default_rng(42871).integers(0,n,(10000,n))
                    for k in metrics:
                        vals=a[k].to_numpy()
                        rec[k]=vals.mean()
                        rec[k+'_lo'],rec[k+'_hi']=np.quantile(vals[ix].mean(1),[.025,.975])
                    rows.append(rec)
        if rows:save(pd.DataFrame(rows),tag+suffix+'_pairs')
def bridge():
    a=pd.read_csv(R/'bridge.csv.gz',float_precision='round_trip')
    assert set(a.seed)==set(range(41100,41116)) and set(a.arm)==set(['local','guard','static','direct'])
    key=['seed','batch','j']
    assert not a.duplicated(key+['arm']).any()
    assert a.groupby(key).size().eq(4).all()
    assert a.groupby(key)[['key','at','due']].nunique().eq(1).all().all()
    assert (a.groupby(['seed','arm']).batch.nunique()==40).all()
    assert a.site.isin([-1,0,1]).all() and a.loc[a.arm=='local','site'].max()==0
    assert (a.site.eq(-1)==a.end.eq(0)).all()
    assert (a.site.eq(1)==a.worker_cpu.gt(0)).all()
    assert (a.site.eq(-1)==a.eta.gt(a.due)).all()
    assert a.loc[a.site>=0,'bytes_out'].gt(0).all()
    assert a.groupby('key').bytes_out.max().gt(0).all()
    for _,x in a[a.site>=0].groupby(['seed','arm','site']):
        assert (x.start>=x['at']).all() and (x.end>=x.start+x.span-1e-6).all()
        assert (x.start.to_numpy()[1:]>=x.end.to_numpy()[:-1]).all()
    a['on']=100*(a.end.gt(0)&a.end.le(a.due))
    a['reject']=100*a.site.eq(-1)
    a['remote']=100*a.site.eq(1)
    a['latency']=(a.end-a['at']).where(a.site.ge(0))*1000
    a['late']=100-a.on-a.reject
    a['roundtrip']=a.span.where(a.site.eq(1))*1000
    a['error']=abs(a.span-a.pred).where(a.site.ge(0))*1000
    g=a.groupby(['seed','arm'])
    z=g[['on','reject','remote','late','roundtrip','error']].mean()
    z['n']=g.size()
    z['p95_ms']=g.latency.quantile(.95,interpolation='higher')
    z=z.reset_index()
    save(z,'bridge_seeds')
    compare('bridge',z,['on','reject','late','remote','p95_ms','error'],refs=['direct','static'])
    b=a[a.site==1]
    print('total,remote,up,down',len(a),len(b),len(b)*65536,b.bytes_out.sum())
    print(b[['roundtrip','worker_cpu']].quantile([.5,.95]))
    print('remote by arm',b.groupby('arm').size().to_dict())
def live(tag):
    src=R/tag
    s=Path('../v9/live/analyze.py').read_text()
    s=s[s.index('n=batch*jobs'):s.index("save(u[keys+scores]")]
    s=s.replace('gate=[0,1]','gate=[1]').replace('.eq(10).all() and a.order.between(0,9)', '.eq(len(arms)).all() and a.order.between(0,len(arms)-1)')
    multi=tag in ('multi','minutes','remote_priority','remote_priority_long')
    long=tag in ('sustained','minutes','remote_priority_long')
    if multi:
        s=s.replace('work*factor//10 for factor in (17,21,25)','factor for factor in (90000,120000,150000)')
    rates=[32] if long else [32,120]
    arms=['direct','bounded','budget'] if long else ['direct','bounded','budget','guard','cold','pooled','fixed','ar']
    batch=1500 if long else 30
    ids=[41300] if long else list(range(41200,41220))
    if multi:
        if not long:arms=['cold','direct','guard','bounded','budget']
        ids=[41500] if long else list(range(41400,41412))
        batch=1500 if long else 45
    if tag=='sweep':
        arms=['direct','cold','fixed','bounded','one','six','elastic']
        ids=list(range(41600,41612));batch=20
    if tag in ('priority','remote_priority','remote_priority_long'):
        arms=['direct','priority','shortlist']
        ids=[41800] if long else list(range(41700,41712));batch=1500 if long else 25
    import hashlib
    scope=dict(pd=pd,np=np,src=src,rates=rates,arms=arms,batch=batch,ids=ids,steps=[20000],jobs=8,h=4,hashlib=hashlib)
    exec(s,scope)
    u,b=scope['u'],scope['b']
    if multi:
        assert (u.pack_count+u.rpcs==u.opened).all() and u.rpcs.sum()>0
        print('RPC calls, outbound, returned, total us, worker CPU ns',u.rpcs.sum(),65536*u.rpcs.sum(),u.rpc_out.sum(),u.rpc_time_us.sum(),u.rpc_cpu_ns.sum())
        assert u.rpc_out.gt(0).equals(u.rpcs.gt(0))
    assert (u.pack_count==u.light+u.mid+u.high).all() and (multi or u.pack_count.eq(u.opened).all())
    for k,p in [('mae','ae_us'),('mae_cold','cold_ae_us'),('mae_fixed','fixed_ae_us'),('observed','service_us')]:
        u[k]=u[p]/u.pack_count/1000
    u['on']=u.on_pct
    save(u,tag+'_streams')
    b['t_s']=b.batch//50
    save(b.groupby(['arm','mbps','t_s'],as_index=False)[['on_pct','reject_pct','lag_us','query_ok','hits_pct','plan_us']].mean(),tag+'_time')
    print('offered and verified blocks',len(b)*8,u.checked.sum())
    compare(tag,u,['on','reject_pct','late_pct','plan_us','p95_ms','cpu_ms','network_kb','mae','mae_cold','mae_fixed','observed'],['mbps'],[r for r in ['direct','bounded','cold','pooled','priority'] if r in arms])
def sim():
    a=pd.read_csv(R/'sim.csv.gz',dtype={'hash':str})
    from run import arms
    keys=['seed','bw','rate']
    assert set(a.seed)==set(range(42000,42030)) and set(a.arm)==set(arms)
    assert len(a)==3600 and not a.duplicated(keys+['arm']).any()
    assert a.groupby(keys).hash.nunique().eq(1).all()
    assert (a.good+a.rejected==a.n).all() and (a.extra*5<=a.ind).all()
    z=a.merge(a[a.arm=='direct'][keys+['good']],on=keys)
    assert len(z)==len(a) and (z.good_x-z.good_y==z.gain-z.loss).all()
    assert a.groupby('arm').n.sum().eq(345600).all()
    assert a.query('arm=="he"').pgd.sum()>0 and a.query('arm=="hecache"').moves.sum()>0
    assert a.query('arm=="zhucache"').dp.sum()>0 and a.query('arm=="amadeo"').placed.sum()>0
    a['on']=100*a.good/a.n;a['us']=a.plan_ns/1000/a['all']
    a['mc']=(a.base+a.extra+a.lookup)/200/a['all']
    a['kb']=(a.up+a.down+a.bg)/1000/a['all']
    a['p95_ms']=a.p95_us/1000
    a['decision']=a.d99/1000
    save(a.groupby('arm',as_index=False)[['n','pgd','unstable','moves','proposals','placed','dp','gain','loss']].sum(),'actions')
    compare('sim',a,['on','us','mc','kb','p95_ms','decision','worst'],keys[1:],['direct','adaptive'])
if __name__=='__main__':
    for mode in (sys.argv[1:] or ['bridge','measured','sustained','sim','multi','minutes','sweep','priority','remote_priority','remote_priority_long']):
        if mode in ('measured','sustained','multi','minutes','sweep','priority','remote_priority','remote_priority_long'):live(mode)
        else:globals()[mode]()
