"""Binary model round-trip and held-out paired 64-step simulator trajectories."""
from pathlib import Path
import csv, hashlib, json, sys
import numpy as np
import torch
sys.path.insert(0,str(Path('../../v8/src/dgma').resolve()))
from diagnostics import load_weights
from train import Actor, Roll, device, act, tensor
torch.set_num_threads(1)
r=Path('results')
folder=Path('runs/dgma')
models=Path('models')
chosen=json.loads((r/'selected.json').read_text())
winner=chosen['seed']
actors={'zero':None,'v8':load_weights(Path('../../v8/src/dgma/actor.bin'))}
for seed in (50101,50102,50103):
    torch.manual_seed(seed)
    actors[f'initial_{seed}']=Actor().to(device).eval()
    dest=models/('actor.bin' if winner==seed else f'actor_{seed}.bin')
    actors[f'best_{seed}']=load_weights(dest)
    if (folder/f'last_{seed}.bin').exists():
        actors[f'final_{seed}']=load_weights(folder/f'last_{seed}.bin')
a=actors[f'best_{winner}']
oracle=Roll(72009,2)
oracle.load[:]=1.
oracle.x=oracle.gen()
with (folder/'oracle.bin').open('wb') as f:
    oracle.x.tofile(f)
    act(a,tensor(oracle.x),0).cpu().numpy().tofile(f)
assert all(torch.equal(q,v) for q,v in zip(load_weights(models/'initial.bin').parameters(),
                                           actors[f'initial_{winner}'].parameters()))
hashes=set()
archive=all(f'final_{i}' in actors for i in (50101,50102,50103))
if archive or not (models/'oracle.bin').exists():
    (models/'oracle.bin').write_bytes((folder/'oracle.bin').read_bytes())
with ((r if archive else folder)/'trajectories.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['policy','mode','group','input','n','utility','on_pct'])
    for name,actor in actors.items():
        for mode in (1,0):
            p=Roll(72000,320,mode)
            totals=np.zeros((320,3))
            signature=hashlib.sha256()
            for t in range(64):
                state=p.x
                for part in (state[:,:,:40],state[:,:,70:74]):
                    signature.update(np.ascontiguousarray(part).tobytes())
                actions=(act(actor,tensor(state),0).cpu().numpy() if actor is not None
                         else np.zeros((320,10,110),np.float32))
                rewards,hits=p.step(actions)
                totals+=np.column_stack([(state[:,:,73]>0).sum(1),rewards.sum(1),hits.sum(1)])
            sig=signature.hexdigest()
            hashes.add(sig)
            assert len(hashes)==1
            grouped=totals.reshape(20,16,3).sum(1)
            for i,(n,u,h) in enumerate(grouped):
                writer.writerow([name,'raw' if mode else 'plus',i,sig,int(n),u/n,100*h/n])
            print(name,mode,totals.sum(0),flush=True)
