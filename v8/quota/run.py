"""Run from v8/quota on the same host as the completed v8 CPU-speed panel."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
import csv,os,itertools,subprocess,hashlib,io,json,time,gzip
from collections import defaultdict
P=Path('_private')
arms='pace eco greedy none edf zhu_early'.split()
credit=[65,85,100]
grid=list(itertools.product(credit,['burst','batch'],[10,100],range(12200,12220)))
def ready():
    while Path('../runs/time').exists() and not Path('../results/time_audit.json').exists():
        time.sleep(4)
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(r):return tuple(map(str,[r[x] for x in ('load','bw','seed','method')]))
fields='seed method hash n on_time mean_ms p95_ms p99_ms requests blocks ind_mc base_mc extra_mc pre_mc queries lookup_mc hits joins fg_kb bg_kb writes_kb peak_kb flag_check'.split()
def one(case):
    pct,load,bw,seed=case
    d=P/'runs'/f'{pct}_{load}_{bw}_{seed}'
    ready()
    subprocess.run([str(P/'quota8'),str(d),str(seed),load,str(bw),'3600','24','100','-1','100','0','5','0','0',*arms],
        check=True,env={**os.environ,'CREDIT_PCT':str(pct)})
    cap=pct*240000
    with next(d.glob('scores_*.csv')).open() as f: scores=list(csv.DictReader(f))
    assert [z['method'] for z in scores]==arms and len({z['hash'] for z in scores})==1
    out=[];ledger=[]
    for r in scores:
        method=r['method']
        shared=dict(credit_pct=pct,load=load,bw=bw,seed=seed,method=method)
        with (d/f'ledger_{method}.csv').open() as f:
            l=[{k:int(v) for k,v in z.items()} for z in csv.DictReader(f)]
        assert [s['site'] for s in l]==list(range(10))
        stalls=busy=wait=mc=tight=after=0
        for s in l:
            vals=[s['f'+str(i)] for i in range(128)]
            assert min(vals)>=0 and max(vals)<=cap and sum(vals)==s['service_us']
            assert 0<=sum(vals)*s['mhz']-s['mc']*10**6<max(1,s['calls'])*s['mhz']
            stalls+=s['stalls'];busy+=sum(vals);wait+=s['wait_us'];mc+=s['mc']
            tight+=vals[:26].count(cap);after+=sum(vals[26:])
            last=max([25]+[i for i,v in enumerate(vals) if v])
            ledger.append({**shared,**{k:v for k,v in s.items() if not k.startswith('f')},
                           'frame_us':' '.join(map(str,vals[:last+1]))})
        assert mc==sum(int(r[k]) for k in ['base_mc','extra_mc','pre_mc','lookup_mc'])
        assert pct!=100 or stalls==wait==0
        x={k:r[k] for k in fields};x.update(shared)
        y=ref[key(x)]
        for k in fields:
            if pct!=100 and k not in ('hash','ind_mc','n','requests','blocks'): continue
            if k in ('mean_ms','p95_ms','p99_ms'):assert abs(float(x[k])-float(y[k]))<1e-4
            else:assert str(x[k])==y[k],(case,method,k,x[k],y[k])
        x.update(stalls=stalls,service_us=busy,wait_us=wait,tight_frames=tight,after_end_us=after,total_mc=mc)
        out.append(x)
    return out,ledger
def save(p,rows):
    stream=io.StringIO()
    w=csv.DictWriter(stream,list(rows[0]),lineterminator='\n')
    w.writeheader();w.writerows(rows)
    b=stream.getvalue().encode()
    Path(p).write_bytes(gzip.compress(b,mtime=0) if p.endswith('.gz') else b)
if __name__=='__main__':
    ready()
    src='../results/cpu.csv.gz'
    with gzip.open(src,'rt') as f:ref={key(r):r for r in csv.DictReader(f) if r['cpu']=='100'}
    assert ref
    t=time.time()
    rows=[];receipts=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i,(scores,ledger) in enumerate(pool.map(one,grid),1):
            rows.extend(scores);receipts.extend(ledger)
            if i%20==0:print(i,round(time.time()-t,2),flush=True)
    assert len(rows)==1440 and len(receipts)==14400
    save('scores.csv.gz',rows);save('ledger.csv.gz',receipts)
    report=[]
    for pct,m,load,bw in itertools.product(credit,arms,['all','burst','batch'],[0,10,100]):
        g=[r for r in rows if r['credit_pct']==pct and r['method']==m and
           (not bw or r['bw']==bw) and (load=='all' or r['load']==load)]
        report.append(dict(credit_pct=pct,method=m,load=load,bw=bw,cases=len(g),
            on_time_pct=mean(100*int(r['on_time'])/int(r['n']) for r in g),
            p95_ms=mean(float(r['p95_ms']) for r in g),
            mc_pct=mean(100*r['total_mc']/int(r['ind_mc']) for r in g),
            full_pct=mean(100*r['tight_frames']/260 for r in g),
            mean_stalls=mean(r['stalls'] for r in g),
            mean_stall_s=mean(r['wait_us']/1e6 for r in g)))
    save('summary.csv',report)
    audit=json.loads((P/'audit.json').read_text())
    audit.update(cases=len(grid),rows=len(rows),reference=h(src),reference_matches_at_100=480,
        sites=len(receipts),workers=2,sha256={p:h(p) for p in ('scores.csv.gz','ledger.csv.gz','summary.csv')})
    Path('audit.json').write_text(json.dumps(audit,indent=2)+'\n')
