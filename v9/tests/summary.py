"""Check publication counts against raw cases and replay one trace with rebuilt binaries."""
import csv,gzip,json,hashlib,subprocess,io
from pathlib import Path
import pandas as pd
r=Path('results')
q=pd.read_csv(r/'conditional.csv')
assert len(q)==2000 and set(q.seed)==set(range(37000,39000))
assert q[['best','direct','adaptive']].sum().tolist()==[5209,5030,5118]
assert (q.adaptive==q.best).sum()==1910
assert (q.adaptive>=q.direct).all() and (q.best>=q.adaptive).all()
for name,exe in [('main','bin/bench'),('second','bin/second/bench')]:
    cfg=json.loads((r/(name+'.json')).read_text())
    for f,h in cfg.get('sources',cfg).items():
        if f.endswith('.hpp'):assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==h
    with gzip.open(r/(name+'.csv.gz'),'rt') as src:
        panel=list(csv.DictReader(src))
    a=panel[0]
    cohort={b['arm']:b for b in panel if all(b[k]==a[k] for k in ['seed','bw','rate'])}
    assert len(cohort)==(19 if name=='main' else 9)
    assert sum(int(x['n']) for x in panel if x['arm']=='direct')==345600
    args=[exe,a['seed'],a['bw'],a['rate'],'60','50','0','16','0',*cohort]
    fresh=list(csv.DictReader(io.StringIO(subprocess.check_output(args,text=True))))
    assert len(fresh)==len(cohort)
    for b in fresh:
        prev=cohort[b['arm']]
        assert hashlib.sha256(b['flags'].encode()).hexdigest()[:16]==prev['check']
        for k in ('n','all','hash','good','rejected','base','extra','lookup','up','down','bg','tests','groups','ports'):
            assert b[k]==prev[k],(name,k,b['arm'])
p=json.loads((r/'tables'/'primary.json').read_text())
assert 0.4809<p['gain_pp']<0.4811 and p['pass_cost'] and not p['pass_gain']
for label,count in [('results',800),('extension',160),('sensitivity',240)]:
    d=pd.read_csv(Path('live')/label/'trials.csv')
    assert len(d)==count and d.query_n.eq(640).all()
print('PASS conditional optima and two full simulation input replays, primary target and stream counts')
