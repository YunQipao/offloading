"""Use only raw validation utility to fix model and epoch, never v8 trial scores."""
from pathlib import Path
import hashlib, json, shutil
r=Path('runs/dgma')
res=Path('results/dgma')
res.mkdir(parents=True,exist_ok=True)
candidates=[]
for seed in [50101,50102,50103]:
    log=r/f'{seed}.json'
    u=json.loads(log.read_text())
    f=r/f'{seed}.bin'
    assert hashlib.sha256(f.read_bytes()).hexdigest()==u['hash']
    assert u['epoch'] and u['score']==max(l['raw_utility'] for l in u['validation'])
    candidates.append((u['score'],seed))
    shutil.copyfile(log,res/log.name)
score,seed=max(candidates)
print('DGMA seed',seed,'raw validation utility',score)
shutil.copyfile(r/f'{seed}.bin','src/dgma/actor.bin')
shutil.copyfile(r/f'{seed}.oracle','src/dgma/oracle.bin')
(res/'selected.txt').write_text(str(seed)+'\n')
