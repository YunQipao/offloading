"""Freeze the best actor using only the same 13,547 validation requests."""
import json, hashlib, shutil
from pathlib import Path
models=Path('models')
models.mkdir(exist_ok=True)
folder=Path('runs/dgma')
logs=Path('results/training')
def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
candidates=[]
for seed in (50101,50102,50103):
    history=json.loads((logs/f'{seed}.json').read_text())
    assert history['seed']==seed and history['validation_seed']==71001
    assert [x['block'] for x in history['validation']]==list(range(0,1025,32))
    best=max(history['validation'],key=lambda x:x['raw_utility'])
    assert best['block']==history['selected'] and best['raw_utility']==history['score']
    assert history['sha256']==digest(folder/f'{seed}.bin')
    assert history['updates']==8177 and history['transitions']==131072
    candidates.append((history['score'],seed,history['selected']))
score,seed,step=max(candidates)
shutil.copyfile(folder/f'{seed}.bin',models/'actor.bin')
for j in (50101,50102,50103):
    if j!=seed:shutil.copyfile(folder/f'{j}.bin',models/f'actor_{j}.bin')
shutil.copyfile(folder/f'initial_{seed}.bin',models/'initial.bin')
out=dict(seed=seed,block=step,raw_validation_utility=score,
    rule='max raw validation utility, earliest block in each run, largest seed on ties',
    validation_seed=71001,sha256={p.name:digest(p) for p in sorted(models.glob('*.bin')) if p.name!='oracle.bin'},
    old_sha256=digest('../../v8/src/dgma/actor.bin'))
Path('results/selected.json').write_text(json.dumps(out,indent=2)+'\n')
print(out,flush=True)
