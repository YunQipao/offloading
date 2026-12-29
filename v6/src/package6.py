"""Publish aggregate metrics, not request-level logs or input data."""
import itertools,json,gzip,shutil,csv,hashlib
from pathlib import Path
import numpy as np
import pandas as pd

R=Path('results')

def simulation(panel):
    root=Path('runs')/panel
    report=json.loads(Path('checks',panel+'.json').read_text())
    for name in ['scores','pairs']+(['net'] if panel!='Guard' else []):
        files=sorted(root.glob(name+'_*.csv'))
        assert len(files)==report['streams']
        header=None
        with gzip.GzipFile(filename=str(R/(panel+'_'+name+'.csv.gz')),mode='wb',mtime=0) as out:
            for p in files:
                with p.open('rb') as f:
                    line=f.readline()
                    if not header:header=line;out.write(header)
                    assert header==line
                    shutil.copyfileobj(f,out)
    shutil.copyfile(root/'complete.json',R/(panel+'_run.json'))
    shutil.copyfile(Path('checks',panel+'.json'),R/(panel+'_audit.json'))

def fire():
    f=pd.read_csv(R/'fire.csv')
    days=pd.read_csv(R/'fire_days.csv')
    info=json.loads((R/'fire_observed.json').read_text())
    trace=Path('checks/fire.txt')
    assert hashlib.sha256(trace.read_bytes()).hexdigest()==info['trace_sha256']
    lines=trace.read_text().splitlines()
    stamps=np.array([x.split()[0] for x in lines[1:]])
    assert len(stamps)==info['selected']
    out=[]
    for (v,k),g in f.groupby(['workers','slots']):
        marks={}
        for r in g.itertuples():
            bits=np.fromfile(f'runs/private/fire_{v}_{k}_{r.method}.u8',dtype='uint8')
            assert len(bits)==r.n and bits.max()<=1 and r.on_time==bits.sum()
            marks[r.method]=bits.astype(bool)
            t=days[(days.workers==v)&(days.slots==k)&(days.method==r.method)]
            for d in t.itertuples():
                assert (stamps==d.day).sum()==d.n and bits[stamps==d.day].sum()==d.on_time
            for c in t.columns:
                if c not in ('day','method','workers','slots','p95_ms'):
                    assert t[c].sum()==getattr(r,c)
        for a,b in itertools.combinations(marks,2):
            x,y=marks[a],marks[b]
            out.append((v,k,a,b,len(x),int(np.sum(x&~y)),int(np.sum(~x&y)),int(x.sum())-int(y.sum())))
    assert len(out)==180
    pd.DataFrame(out,columns='workers slots new reference n rescued harmed net'.split()).to_csv(R/'fire_pairs.csv',index=False)
    print('Checked Firefox',len(f)*len(stamps),'flags',len(out),'pairs')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    simulation('Guard')
    simulation('Joint')
    from audit6 import audit, joint_cases
    extra='off joint lru fast fixed sync gate gate_fixed gate_fast gate_lru budget gate_budget'.split()
    review=audit(Path('runs/Extra'),range(9300,9330),joint_cases(),extra)
    Path('checks/Extra.json').write_text(json.dumps(review,indent=2,sort_keys=True)+'\n')
    simulation('Extra')
    methods='off joint gate budget switch switch_fast switch_fixed switch_budget'.split()
    cases={f'j_{kind}_{bw}':n for kind,n in [('burst',4680),('dense',7056),('batch',5760),('stream',5760),('mix',5760)] for bw in [5,10,15,25,50,100]}
    review=audit(Path('runs/Confirm'),range(9400,9430),cases,methods)
    Path('checks/Confirm.json').write_text(json.dumps(review,indent=2,sort_keys=True)+'\n')
    simulation('Confirm')
    spec=json.loads(Path('stress.json').read_text())
    cases={f'j_{kind}_{bw}':n for kind,n in spec['requests'].items() for bw in spec['mbps']}
    review=audit(Path('runs/Stress'),range(*spec['range']),cases,spec['methods'])
    Path('checks/Stress.json').write_text(json.dumps(review,indent=2,sort_keys=True)+'\n')
    simulation('Stress')
    fire()
