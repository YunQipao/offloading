"""Exploratory repeated experiment. Reuse the first driver, freezing new inputs."""
from pathlib import Path
import sys
import subprocess

def build():
    s=Path('bench_live.cpp').read_text()
    def change(a,b):
        nonlocal s
        assert s.count(a)==1, a
        s=s.replace(a,b)
    change('11+4*ui(rng,0,2)','17+4*ui(rng,0,2)')
    change('RNG order(102791)','RNG order(927601)')
    change('{{0,8},{1,8},{0,80},{1,80}}','{{1,16},{1,32}}')
    change('if(mbps==8)','if(mbps==16)')
    change('for(int i=0;i<int(methods.size());i++)play(out,seed,i,methods[i],q,net,shared);',
           '''for(int rep=0;rep<3;rep++){
                for(int i=0;i<int(methods.size());i++)
                    play(out,seed,6*rep+i,methods[i],q,net,shared);
                rotate(methods.begin(),methods.begin()+2,methods.end());
            }''')
    Path('tmp/repeat.cpp').write_text(s)
    run=Path('run.sh').read_text().replace('bench_live.cpp','tmp/repeat.cpp').replace('tmp/live','tmp/repeat')
    run=run.replace('sha256sum tmp/corpus','sha256sum repeat.py bench_live.cpp tmp/corpus')
    run=run.replace('python3 -B analyze.py','python3 -B repeat.py analyze')
    Path('tmp/repeat.sh').write_text(run.replace('cd "$(dirname "$0")"','cd "$(dirname "$0")/.."'))

def analyze(path):
    import numpy as np
    import pandas as pd
    s=pd.read_csv(path/'trials.csv',dtype={'plan_hash':str})
    q=pd.read_csv(path/'requests.csv')
    cal=pd.read_csv(path/'calibration.csv')
    assert len(cal)==52 and set(cal.key)==set(range(52))
    assert cal.raw_bytes.eq(65536).all() and (cal.median_cpu_us-cal.mc*20).abs().max()<11
    methods=['pace','eco','greedy','edf','none','amadeo']
    n=s.seed.nunique()
    assert n>0 and len(q)==n*12 and len(s)==n*36
    assert set(s.seed)==set(q.seed) and set(s.method)==set(methods)
    assert set(s.mbps)=={16,32} and set(s.shared)=={1} and set(q.shared)=={1}
    assert set(s.order)==set(range(18))
    s['rep']=s.order//6
    s['slot']=s.order%6//2
    for col in ['rep','slot']:
        assert not s.duplicated(['seed','mbps','method',col]).any()
    assert not s.duplicated(['seed','mbps','order']).any()
    assert not q.duplicated(['seed','job']).any()
    assert set(q.job)==set(range(12)) and s.plan_ns.gt(0).all() and s.cpu_ns.gt(0).all()
    assert (s.remote*cal.payload_bytes.min()<=s.bytes).all()
    assert (s.remote*cal.payload_bytes.max()>=s.bytes).all()
    assert s.groupby(['seed','mbps','method'])[['plan_hash','copies','compressions','remote','bytes','tests']].nunique().eq(1).all().all()
    f=s[[f'job{j}_us' for j in range(12)]].to_numpy()
    assert (f>0).all() and (f.max(axis=1)*1000<=s.wall_ns).all()
    due=q.pivot(index='seed',columns='job',values='due_us').reindex(s.seed).to_numpy()
    assert np.isfinite(due).all()
    inputs=q.melt(id_vars=['seed','dst','job','due_us'],value_vars=[f'key{k}' for k in range(4)],value_name='chunk')
    assert not inputs.duplicated(['seed','dst','chunk']).any()
    count=inputs.groupby('seed').chunk.nunique().rename('count')
    assert (s.compressions-s.copies==s.merge(count,on='seed')['count']).all()
    assert s[s.method.isin(['amadeo','edf','none'])].copies.eq(0).all()
    expected=inputs.merge(cal,left_on='chunk',right_on='key',validate='many_to_one').groupby(['seed','job','due_us']).mc.sum().reset_index()
    assert len(expected)==len(q) and set(expected.due_us/(2*expected.mc)).issubset({17.,21.,25.})
    s['on_pct']=100.*(f<=due).mean(axis=1)
    s['mean_ms']=f.mean(axis=1)/1e3
    s['cpu_ms']=s.cpu_ns/(1e6*12)
    s['plan_us']=s.plan_ns/1000
    s['wire_kb']=s.bytes/12000
    s['wall_ms']=s.wall_ns/1e6
    stats=['on_pct','mean_ms','cpu_ms','plan_us','wire_kb','copies','tests','wall_ms']
    levels,pairs=[],[]
    boot=np.random.default_rng(495313).integers(n,size=(10000,n))
    for label,t in [('overall',s)]+[(f'shared_{b}',g) for b,g in s.groupby('mbps')]:
        z=t.groupby(['method','seed'])[stats].mean()
        for method in methods:
            g=t[t.method.eq(method)].sort_values(['seed','mbps','rep'])
            a=t[t.method.eq('eco')].sort_values(['seed','mbps','rep'])
            levels.append(dict(env=label,method=method,batches=len(g),jobs=len(g)*12,**g[stats].mean().to_dict(),
                               p95_ms=np.quantile(f[g.index],.95)/1e3,plan95_us=np.quantile(g.plan_us,.95)))
            if method=='eco':continue
            diff=z.loc['eco']-z.loc[method]
            row=dict(env=label,reference=method,same_plans=int((a.plan_hash.to_numpy()==g.plan_hash.to_numpy()).sum()/3),
                     plans=int(len(a)/3))
            for field in ['on_pct','cpu_ms','plan_us','wire_kb']:
                v=diff[field].to_numpy()
                row[field]=v.mean()
                row[field+'_lo'],row[field+'_hi']=np.quantile(v[boot].mean(axis=1),[.025,.975])
            pairs.append(row)
    for fname,data in [('levels',levels),('paired',pairs)]:
        df=pd.DataFrame(data)
        df.to_csv(path/(fname+'.csv'),index=False,float_format='%.6f')
        print(df.head(6).round(3).to_string(index=False))

if __name__=='__main__':
    if sys.argv[1]=='analyze':
        analyze(Path(sys.argv[2]))
    elif sys.argv[1]=='prepare':
        build()
    elif sys.argv[1]=='run':
        build()
        subprocess.run(['bash','tmp/repeat.sh',sys.argv[2],'29831','30'],check=True)
    else:
        raise SystemExit('repeat.py run|analyze PATH or repeat.py prepare')
