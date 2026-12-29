"""Standalone audit of the exported receipts. Run from v8/quota."""
import csv, gzip, hashlib, json, random
from pathlib import Path
from collections import defaultdict
from statistics import mean
from itertools import product
def rows(p):
    with gzip.open(p,'rt') as f:return list(csv.DictReader(f))
a=json.loads(Path('audit.json').read_text())
for p,expected in [*a['sha256'].items(),('../results/cpu.csv.gz',a['reference'])]:
    assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==expected
scores=rows('scores.csv.gz')
ledger=rows('ledger.csv.gz')
baseline=rows('../results/cpu.csv.gz')
def ref(x):return (x['seed'],x['load'],x['bw'],x['method'])
def key(x):return ref(x)+(x['credit_pct'],)
sites=defaultdict(dict)
for z in ledger:
    d=sites[key(z)];n=int(z['site']);assert n not in d
    d[n]=z
base={ref(y):y for y in baseline if y['cpu']=='100'}
assert len(scores)==len(sites)==len(set(key(z) for z in scores))==1440
assert len(ledger)==14400
pairs=defaultdict(dict);served=0
for x in scores:
    pct=int(x['credit_pct']); cap=pct*240000
    d=sites[key(x)]
    assert set(d)==set(range(10))
    fields='service_us wait_us stalls mc'.split()
    total={k:sum(int(v[k]) for v in d.values()) for k in fields}
    assert total['mc']==int(x['total_mc'])==sum(int(x[k]) for k in ['base_mc','extra_mc','pre_mc','lookup_mc'])
    assert 25*int(x['queries'])==int(x['lookup_mc'])
    assert all(total[k]==int(x[k]) for k in fields[:3])
    full=after=0
    for s in d.values():
        v=list(map(int,s['frame_us'].split()))
        assert len(v)>=26 and max(v)<=cap and min(v)>=0 and sum(v)==int(s['service_us'])
        hz=int(s['mhz'])
        assert 0<=hz*sum(v)-int(s['mc'])*10**6<max(1,int(s['calls']))*hz
        served+=len(v);full+=v[:26].count(cap);after+=sum(v[26:])
    assert full==int(x['tight_frames']) and after==int(x['after_end_us'])
    b=base[ref(x)]
    assert x['hash']==b['hash']
    if pct==100:
        assert int(x['stalls'])==int(x['wait_us'])==0
        for k in ('on_time','flag_check','base_mc','extra_mc','pre_mc','lookup_mc','fg_kb','bg_kb','writes_kb'):
            assert x[k]==b[k]
    k=(pct,x['seed'],x['load'],x['bw'])
    pairs[k][x['method']]=100*float(x['on_time'])/int(x['n'])
print(len(sites),'rows,',len(ledger),'station histories,',served,'station frames verified')
rng=random.Random(97412)
with Path('paired.csv').open('w',newline='') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['quota_pct','reference','eco_minus_reference_pp','lower95','upper95'])
    for pct,m in product([65,85,100],['pace','greedy','none','edf','zhu_early']):
        bins=defaultdict(list)
        for (q,s,load,bw),r in pairs.items():
            if q==pct:bins[s].append(r['eco']-r[m])
        assert len(bins)==20 and all(len(v)==4 for v in bins.values())
        means=list(map(mean,bins.values()))
        draws=sorted(sum(rng.choices(means,k=20))/20 for _ in range(10000))
        w.writerow([pct,m,mean(means),draws[250],draws[9749]])
