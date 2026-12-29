"""Verify archived policy selection and paired diagnostics without PyTorch."""
from pathlib import Path
import json, csv, hashlib
import numpy as np

def verify():
    result=Path("results/dgma")
    models={}
    for seed in [50101,50102,50103]:
        log=json.loads((result/f'{seed}.json').read_text())
        assert log['seed']==seed and log['shares']>0
        assert [r['epoch'] for r in log['validation']]==list(range(0,301,20))
        val=max(log['validation'],key=lambda r:r['raw_utility'])
        assert val['epoch']==log['epoch'] and val['raw_utility']==log['score']
        assert np.allclose(np.sum(log['weights'],axis=1),1)
        models[seed]=log
    selected=max(models,key=lambda s:models[s]['score'])
    assert int((result/'selected.txt').read_text())==selected
    assert hashlib.sha256(Path('src/dgma/actor.bin').read_bytes()).hexdigest()==models[selected]['hash']
    groups={}
    with (result/'paired.csv').open() as fi:
        for r in csv.DictReader(fi):
            g=groups.setdefault(int(r['seed']),{})
            k=r['decoder'],r['policy']
            assert k not in g and 0<=float(r['on'])<=1
            assert np.isfinite(float(r['reward']))
            g[k]=r
    assert set(groups)==set(range(61000,61030))
    policies={'zero'} | {f'{name}_{s}' for name in ['initial','trained'] for s in models}
    for g in groups.values():
        assert set(g)=={(d,p) for p in policies for d in ['raw','enhanced']}
        assert len({(r['input'],r['tasks']) for r in g.values()})==1
    print('Selected training seed',selected)
    print('Tasks per arm',sum(int(g['raw','zero']['tasks']) for g in groups.values()))
    boot=np.random.default_rng(73001).integers(0,30,(10000,30))
    for d in ['raw','enhanced']:
        a={p:np.array([float(groups[j][d,p]['on']) for j in sorted(groups)])*100 for p in policies}
        for p in sorted(policies):
            diff=a[f'trained_{selected}']-a[p]
            print(d,p,round(a[p].mean(),4),'pp gap to selected',round(diff.mean(),4),
                  np.round(np.quantile(diff[boot].mean(1),[.025,.975]),4))
if __name__=='__main__': verify()
