"""Audit paired inputs, stage counts and actual completion times, then summarize."""
import pandas as pd, numpy as np, sys, hashlib,json
from pathlib import Path
from run import arms
R=Path('results')
D=R/'tables'
D.mkdir(exist_ok=True)
spec=json.loads(Path('protocol.json').read_text())
def save(d,n):d.to_csv(D/(n+'.csv'),index=False,float_format='%.10g')
def report(tag,d,cols,measures,pairs):
    for suffix,c in [('',[]),('_cells',cols)]:
        save(d.groupby(c+['arm'],as_index=False)[measures].mean(),tag+suffix)
        out=[]
        for cell,y in (d.groupby(c) if c else [((),d)]):
            panel=y.groupby(['seed','arm'])[measures].mean()
            n=y.seed.nunique()
            ix=np.random.default_rng(52700).integers(0,n,(10000,n))
            for a,b in pairs:
                z=panel.xs(a,level=1)-panel.xs(b,level=1)
                assert len(z)==n and z.on.notna().all()
                u=dict(zip(c,cell if isinstance(cell,tuple) else [cell]))
                u.update(arm=a,ref=b,n=n,win=int((z.on>1e-8).sum()))
                for k in ['on','reject','late','plan_us','cpu']:
                    v=z[k].values
                    u[k]=v.mean()
                    if n>=10:u[k+'_lo'],u[k+'_hi']=np.quantile(v[ix].mean(1),[.025,.975])
                out.append(u)
        save(pd.DataFrame(out),tag+suffix+'_pairs')
def live(tag):
    s=Path('../v9/live/analyze.py').read_text()
    s=s[s.index('n=batch*jobs'):s.index("save(u[keys+scores]")]
    s=s.replace('gate=[0,1]','gate=[1]').replace('.eq(10).all() and a.order.between(0,9)', '.eq(len(arms)).all() and a.order.between(0,len(arms)-1)')
    s=s.replace('a.query_n.eq(n*h)','a.query_n.between(batch*h,n*h)').replace('u.query_ok/u.query_n','u.query_ok/(n*h)')
    if tag not in ('local','confirm'):s=s.replace('work*factor//10 for factor in (17,21,25)','factor for factor in (90000,120000,150000)')
    t=spec[tag]
    ids=list(range(t['seed'],t['seed']+t['count']))
    aa=t['arms'].split()
    ctx=dict(pd=pd,np=np,src=R/tag,rates=t['rates'],arms=aa,batch=t['batches'],ids=ids,steps=[20000],jobs=8,h=4,hashlib=hashlib)
    exec(s,ctx)
    u,b,r=ctx['u'],ctx['b'],ctx['r']
    distinct=r.groupby(['seed','batch'])[['k0','k1','k2','k3']].apply(lambda g:np.unique(g.to_numpy()).size).groupby('seed').sum()
    per=t['batches']*8
    assert u.query_n.eq(np.where(u.arm.isin(['old','online','direct']),per*4,u.seed.map(distinct))).all()
    assert (u.pack_count==u.light+u.mid+u.high).all()
    if tag not in ('local','confirm'):
        assert u.rpcs.gt(0).all() and (u.pack_count+u.rpcs==u.opened).all() and u.rpc_out.gt(0).all()
        u['rpc_ms']=u.rpc_time_us/u.rpcs/1000
        print(tag,'RPCs/input/returned',u.rpcs.sum(),u.rpcs.sum()*65536,u.rpc_out.sum())
    else:assert u.pack_count.eq(u.opened).all()
    assert b.loc[b.arm.isin(['one','lite','norisk','fifo','nocopy']),'trials'].le(3).all()
    assert b.loc[b.arm=='nocopy','copies'].eq(0).all()
    u['on']=u.on_pct;u['reject']=u.reject_pct;u['late']=u.late_pct;u['cpu']=u.cpu_ms
    u['asks']=u.query_n/t['batches']
    u['mae']=u.ae_us/u.pack_count/1000
    u['controller_us']=(u.dir_ns+u.write_ns+u.refresh_ns)/t['batches']/1000+u.plan_us
    if tag=='long':
        assert u.wall_us.between(59980000,120000000).all()
        b['window_s']=(b.batch//250)*5
        save(b.groupby(['seed','arm','window_s'],as_index=False)[['on_pct','reject_pct','plan_us','lag_us','hits_pct']].mean(),'windows')
    save(u,tag+'_streams')
    # Match individual arrivals across arms. This is evidence of discordance,
    # not an individual counterfactual under the rejected arm's congestion.
    done,correct=ctx['done'],ctx['correct']
    idx=['seed','mbps','batch']
    def outcomes(arm):
        ix=b[b.arm==arm].sort_values(idx).index
        return done[ix]==0,correct[ix]
    rows=[]
    for a in aa:
        for ref in ['direct','lite','shared']:
            if a==ref:continue
            rej,ok=outcomes(a);rj,win=outcomes(ref)
            rows.append(dict(arm=a,ref=ref,offered=ok.size,rejected_then_success=(rej&win).sum(),reverse=(rj&ok).sum(),
                             rescued=(ok&~win).sum(),lost=(win&~ok).sum()))
    save(pd.DataFrame(rows),tag+'_discordance')
    print(tag,per*len(u),u.checked.sum())
    metrics='on reject late plan_us p95_plan_us controller_us cpu network_kb asks tests_batch p95_ms mae lag_us hit_pct query_timeout_pct'.split()
    if tag not in ('local','confirm'):metrics+=['rpcs','rpc_ms']
    report(tag,u,['mbps'],metrics,[(a,r) for r in ['direct','shared','lite'] for a in aa if a!=r])
def sim():
    a=pd.read_csv(R/'sim.csv.gz',dtype={'hash':str})
    k=['seed','bw','rate']
    assert len(a)==360*len(arms) and set(a.arm)==set(arms) and not a.duplicated(k+['arm']).any()
    assert set(a.seed)==set(range(52000,52030)) and set(a.bw)=={10,25,100} and set(a.rate)=={-4,0,2,6}
    assert a.groupby(k).hash.nunique().eq(1).all() and a.groupby('arm').n.sum().eq(345600).all()
    assert (a.extra*5<=a.ind).all() and (a.good+a.rejected<=a.n).all()
    assert a.loc[a.arm.str.endswith('_native'),['rejected','groups','ports','extra']].eq(0).all().all()
    assert (a.tests<=3*a.batches)[a.arm.str.startswith('lite')].all()
    for arm,col in [('hecache_native','pgd'),('hecache_native','moves'),('zhucache_native','dp'),('amadeo_native','placed')]:
        assert a.loc[a.arm==arm,col].sum()>0
    z=a.merge(a[a.arm=='lite'][k+['good']],on=k)
    assert (z.good_x-z.good_y==z.gain-z.loss).all()
    a['on']=100*a.good/a.n;a['reject']=100*a.rejected/a.n;a['late']=100-a.on-a.reject
    a['cpu']=(a.base+a.extra+a.lookup)/200/a['all']
    a['kb']=(a.up+a.down+a.bg)/1000/a['all']
    a['plan_us']=a.plan_ns/a['all']/1000
    a['d99_us']=a.d99/1000;a['trials']=a.tests/a.batches
    a['copies']=100*a.extra/a.ind;a['check']=a.lookup/a.blocks/10
    save(a.groupby('arm',as_index=False)['n good rejected pgd unstable moves proposals placed dp gain loss blocks joins extra hits lookup groups ports'.split()].sum(),'counters')
    pairs=[(a,b) for b in ['lite','direct','shared'] for a in arms if a!=b]
    for base in ['hecache','zhucache','amadeo']:
        chain=[base+'_'+x for x in 'native adm reuse dup fallback all'.split()]
        pairs.extend(zip(chain[1:],chain));pairs.append((base+'_eft',base+'_native'))
    print('sim',len(a),a.n.sum())
    report('sim',a,k[1:],'on reject late plan_us d99_us cpu kb trials copies check'.split(),pairs)
def transport():
    a=pd.read_csv(R/'transport.csv')
    assert a.seq.tolist()==list(range(len(a))) and a.out_bytes.gt(0).all()
    assert a.service_ns.gt(0).all() and a.received_s.is_monotonic_increasing and a.sent_s.is_monotonic_increasing
    assert a.received_s.iloc[-1]>=115 and (a.received_s>a.sent_s).all()
    assert (a.sent_s.to_numpy()[4:]>=a.received_s.to_numpy()[:-4]).all()
    a['rtt_ms']=1000*(a.received_s-a.sent_s)
    t=a.received_s.iloc[-1]
    out=dict(verified=len(a),seconds=t,returned=a.out_bytes.sum(),sent=65536*len(a),rate=len(a)/t,
             p50=a.rtt_ms.median(),p95=a.rtt_ms.quantile(.95),worker=a.service_ns.mean()/1e6)
    print(out)
    save(pd.DataFrame([out]),'transport')
for tag in sys.argv[1:] or ['sim','local','remote','long','transport','confirm']:
    if tag=='transport':transport();continue
    if tag=='sim':sim()
    else:live(tag)
