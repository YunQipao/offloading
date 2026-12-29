"""Countercheck all three validation winners on identical fresh short training-domain flows.

An independent script: it neither updates parameters nor selects a policy.
"""
from pathlib import Path
import csv, hashlib, json
import numpy as np
import torch
from train import ROOT, Roll, Actor, SEEDS, STEPS, device, tensor, act

def load_weights(path):
    a=Actor()
    with path.open('rb') as f,torch.no_grad():
        assert f.read(8)==b'DGMAv801'
        g=a.g
        p=[g.initial.weight,g.initial.bias,g.priority.weight,g.att]
        for c in g.cells: p.extend(c.parameters())
        p.extend((g.read.weight,g.read.bias))
        for layer in a.layers[::2]: p.extend([layer.w,layer.b])
        for v in p:
            v.copy_(torch.from_numpy(np.fromfile(f,dtype='<f4',count=v.numel()).reshape(tuple(v.shape))))
        assert not f.read()
    return a.to(device).eval()

def evaluate(a,seed,mode):
    env=Roll(seed,64,mode)
    total=np.zeros(3)
    h=hashlib.sha256()
    for _ in range(STEPS):
        x=env.x
        for view in [x[:,:,:40],x[:,:,70:74]]:
            h.update(np.ascontiguousarray(view).tobytes())
        enabled=x[:,:,73]>0
        arr=act(a,tensor(x),0).cpu().numpy() if a is not None else np.zeros((env.b,10,110),np.float32)
        r,met=env.step(arr)
        total+=[enabled.sum(),r.sum(),met.sum()]
    return h.hexdigest(),int(total[0]),total[1]/total[0],total[2]/total[0]

def main():
    torch.set_num_threads(1)
    output=Path('results/dgma')
    selected=int((output/'selected.txt').read_text())
    models={}
    for k in SEEDS:
        path=Path('src/dgma/actor.bin') if k==selected else ROOT/f'{k}.bin'
        if not path.is_file(): continue
        assert json.loads((output/f'{k}.json').read_text())['hash']==hashlib.sha256(path.read_bytes()).hexdigest()
        models[f'trained_{k}']=load_weights(path)
        torch.manual_seed(k)
        models[f'initial_{k}']=Actor().to(device).eval()
    models['zero']=None
    dest=ROOT/'paired.csv'
    with dest.open('w') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['seed','policy','decoder','input','tasks','reward','on'])
        for j in range(61000,61030):
            hashes=set()
            for name,a in models.items():
                for mode in (1,0):
                    key,n,score,on=evaluate(a,j,mode)
                    hashes.add(key)
                    w.writerow([j,name,'raw' if mode else 'enhanced',key,n,score,on])
            assert len(hashes)==1
    print('Verified matched groups',30,'policies',list(models),'saved to',dest)

if __name__=='__main__':main()
