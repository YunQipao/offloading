from pathlib import Path
import hashlib,json,sys
import pandas as pd, numpy as np
from run import arms as simarms
R=Path('results')
D=R/'tables'
D.mkdir(exist_ok=True)
def save(x,file):x.to_csv(D/(file+'.csv'),index=False,float_format='%.10g')
def report(tag,x,cols,scores,refs,contrasts):
    for lbl,keys in [('',[]),('_cells',cols)]:
        save(x.groupby(keys+['arm'],as_index=False)[scores].mean(),tag+lbl)
        rows=[]
        for cell,y in (x.groupby(keys) if keys else [((),x)]):
            w=y.groupby(['seed','arm']).on.mean().unstack()
            assert not w.isna().any().any()
            n=len(w)
            ix=np.random.default_rng(51877).integers(0,n,(10000,n))
            for a,b in sorted(set(contrasts+[(a,b) for b in refs for a in w if a!=b])):
                vals=(w[a]-w[b]).to_numpy()
                lo,hi=np.quantile(vals[ix].mean(1),[.025,.975])
                rec=dict(zip(keys,cell if isinstance(cell,tuple) else [cell]))
                rec.update(arm=a,ref=b,seeds=n,pp=vals.mean(),lo=lo,hi=hi,wins=(vals>1e-9).sum(),losses=(vals< -1.e-9).sum())
                rows.append(rec)
        save(pd.DataFrame(rows),tag+lbl+'_pairs')
def verify():live('verify')
def live(tag='live'):
    cfg=json.loads(Path('protocol.json').read_text())[tag]
    src=R/tag
    s=Path('../v9/live/analyze.py').read_text()
    s=s[s.index('n=batch*jobs'):s.index("save(u[keys+scores]")]
    s=s.replace('gate=[0,1]','gate=[1]').replace('.eq(10).all() and a.order.between(0,9)', '.eq(len(arms)).all() and a.order.between(0,len(arms)-1)')
    ids=list(range(cfg['start'],cfg['start']+cfg['seeds']))
    scope=dict(pd=pd,np=np,src=src,rates=cfg['mbps'],arms=cfg['arms'].split(),batch=cfg['batches'],ids=ids,steps=[20000],jobs=8,h=4,hashlib=hashlib)
    exec(s,scope)
    u,b=scope['u'],scope['b']
    assert (u.pack_count==u.light+u.mid+u.high).all() and u.pack_count.eq(u.opened).all()
    assert u.loc[u.arm=='nocopy','copies'].eq(0).all()
    for k,p in [('mae','ae_us'),('mae_cold','cold_ae_us'),('observed','service_us')]:
        u[k]=u[p]/u.pack_count/1000
    u['on']=u.on_pct
    save(u,tag+'_streams')
    print('live offered, checked',len(b)*8,u.checked.sum())
    report(tag,u,['mbps'],'on reject_pct late_pct plan_us p95_ms cpu_ms network_kb mae mae_cold observed query_timeout_pct hit_pct copies_job tests_batch'.split(),['full','direct','edf'] if tag=='live' else ['full','direct','simple'],[])
def sim():
    a=pd.read_csv(R/'sim.csv.gz',dtype={'hash':str})
    keys=['seed','bw','rate']
    assert set(a.seed)==set(range(51200,51230)) and set(a.arm)==set(simarms)
    assert set(a.bw)=={10,25,100} and set(a.rate)=={-4,0,2,6}
    assert len(a)==360*len(simarms) and not a.duplicated(keys+['arm']).any()
    assert a.groupby(keys).hash.nunique().eq(1).all()
    assert (a.good+a.rejected<=a.n).all() and (a.extra*5<=a.ind).all()
    z=a.merge(a[a.arm=='adaptive'][keys+['good']],on=keys)
    assert len(z)==len(a) and (z.good_x-z.good_y==z.gain-z.loss).all()
    assert a.groupby('arm').n.sum().eq(345600).all()
    for arm,col in [('hecache_native','pgd'),('hecache_native','moves'),('zhucache_native','dp'),('amadeo_native','placed')]:
        assert a.loc[a.arm==arm,col].sum()>0
    f=a.pivot(index=keys,columns='arm',values='fingerprint')
    assert f.amadeo_native.equals(f.amadeo_onlyreuse) and f.amadeo_adm.equals(f.amadeo_reuse)
    assert a.loc[a.arm.str.endswith('_native'),['extra','rejected','groups','ports']].eq(0).all().all()
    a['on']=100*a.good/a.n
    a['reject']=100*a.rejected/a.n
    a['expired']=100*(a.n-a.good-a.rejected)/a.n
    a['us']=a.plan_ns/1000/a['all']
    a['mc']=(a.base+a.extra+a.lookup)/200/a['all']
    a['kb']=(a.up+a.down+a.bg)/1000/a['all']
    a['p95_ms']=a.p95_us.where(a.p95_us>=0)/1000
    a['decision']=a.d99/1000
    a['copy']=100*a.extra/a.ind
    a['hit']=100*a.hits/a.blocks
    a['join']=100*a.joins/a.blocks
    a['trials']=a.tests/a.batches
    save(a.groupby('arm',as_index=False)['n good rejected pgd unstable moves proposals placed dp gain loss blocks joins extra hits lookup groups ports late'.split()].sum(),'actions')
    pairs=[('edf','edfraw'),('edf_nocopy','edf_nomerge'),('both_nocopy','both_nomerge'),('both','both_nocopy'),('hybrid','dynamic'),('both','dynamic'),('adaptive_nocopy','adaptive_nomerge')]
    for base in ['hecache','zhucache','amadeo']:
        for chain in ['native adm reuse dup fallback all','native onlyreuse onlydup','native all','dup all','onlydup dup']:
            seq=[base+'_'+stage for stage in chain.split()]
            pairs.extend(zip(seq[1:],seq))
    report('sim',a,keys[1:],'on reject expired us mc kb p95_ms decision worst copy hit join trials'.split(),['adaptive','direct','edf'],pairs)
    print('sim cases',len(a),'offered',a.n.sum())
def extra():
    a=pd.read_csv(R/'extra.csv.gz',dtype={'hash':str})
    old=pd.read_csv(R/'sim.csv.gz',dtype={'hash':str})
    keys=['seed','bw','rate','hash']
    assert len(a)==3600 and a.groupby(keys).arm.nunique().eq(10).all()
    z=old.merge(a,on=keys+['arm'])
    assert len(z)==1440 and z.fingerprint_x.equals(z.fingerprint_y)
    assert a.extra.le(a.ind/5).all()
    a['on']=100*a.good/a.n
    a['mc']=(a.base+a.extra+a.lookup)/200/a['all']
    a['kb']=(a.up+a.down+a.bg)/1000/a['all']
    a['copy']=100*a.extra/a.ind
    report('extra',a,['bw','rate'],['on','mc','kb','copy'],['adaptive'],[(k+'_eft',k+'_native') for k in ('hecache','zhucache','amadeo')])
    print('matched replay rows',len(z))
if __name__=='__main__':
    for target in sys.argv[1:] or ['live','sim','extra','verify']:globals()[target]()
