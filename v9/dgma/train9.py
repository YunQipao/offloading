"""Long-horizon DGMA adaptation, using the frozen v8 architecture and C++ transition."""
from pathlib import Path
import sys, os, json, time, argparse, copy, csv, hashlib
import numpy as np
import torch
sys.path.insert(0,str(Path('../../v8/src/dgma').resolve()))
from train import Actor, Critic, Replay, Roll, act, device, tensor, mask, export, N, K, B, BATCH, ROOT

SEEDS=(50101,50102,50103)
BLOCKS=1024
HORIZON=64
STEPS=8
CHECK=32
VAL=71001
LOG=Path('results/training')
LOG.mkdir(parents=True,exist_ok=True)


@torch.no_grad()
def assess(actor,seed,b=64):
    env=Roll(seed,b)
    # Same exogenous tasks in both decoder modes.
    twin=Roll(seed,b)
    env.raw.fill(1);env.x[:,:,74]=1.
    twin.raw.fill(0);twin.x[:,:,74]=0.
    total=np.zeros((2,4))
    for t in range(HORIZON):
        assert np.array_equal(env.x[:,:,:30],twin.x[:,:,:30])
        x=np.concatenate([env.x,twin.x])
        actions=act(actor,tensor(x),0).cpu().numpy()
        for i,p in enumerate((env,twin)):
            enabled=p.x[:,:,73]>0
            utility,hit=p.step(actions[i*b:(i+1)*b])
            total[i]+=[enabled.sum(),utility.sum(),hit.sum(),np.abs(actions[i*b:(i+1)*b]).sum()]
    return dict(tasks=int(total[0,0]),raw_utility=total[0,1]/total[0,0],raw_on=total[0,2]/total[0,0],
                plus_utility=total[1,1]/total[1,0],plus_on=total[1,2]/total[1,0])


def train(seed):
    torch.set_num_threads(1)
    start=time.perf_counter()
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed+1000)
    actor=Actor().to(device)
    critic=Critic().to(device)
    at=copy.deepcopy(actor).requires_grad_(False)
    ct=copy.deepcopy(critic).requires_grad_(False)
    fast=device=='cuda' and not os.getenv('NO_GRAPH')
    opts=dict(lr=1e-4,capturable=fast,fused=fast)
    opta=torch.optim.Adam(actor.parameters(),**opts)
    optc=torch.optim.Adam(critic.parameters(),**opts)
    buf=Replay()
    corr=np.zeros((N,N))
    score=-np.inf
    records=[]
    shares=0
    capture=None
    updates=0
    def optimize(x,a,y,r,done):
        with torch.no_grad():
            target=r+.95*ct(y,act(at,y,0))*(1.-done[:,None])
        err=critic(x,a)-target
        loss=err.square().mean()
        optc.zero_grad(set_to_none=True)
        loss.backward()
        optc.step()
        critic.requires_grad_(False)
        policy=-critic(x,mask(x,actor(x.transpose(0,1)).transpose(0,1)),True).mean()
        opta.zero_grad(set_to_none=True)
        policy.backward()
        opta.step()
        critic.requires_grad_(True)
        with torch.no_grad():
            for main,targ in [(actor,at),(critic,ct)]:
                torch._foreach_lerp_(list(targ.parameters()),list(main.parameters()),.01)
        return loss.detach(),policy.detach(),err.detach().abs()

    def update():
        nonlocal capture,updates,inputs,outputs
        batch=buf.sample()
        updates+=1
        if fast and updates>8:
            if capture is None:
                inputs=[x.clone() for x in batch]
                capture=torch.cuda.CUDAGraph()
                with torch.cuda.graph(capture):
                    outputs=optimize(*inputs)
            else:
                for dst,x in zip(inputs,batch):dst.copy_(x)
            capture.replay()
            loss,policy,td=outputs
        else:
            loss,policy,td=optimize(*batch)
        buf.metric[buf.draw,:,0]=td
        return torch.stack((loss,policy,td.mean()))
    inputs=outputs=None
    block_rows=[]
    for block in range(BLOCKS+1):
        stats=[]
        reward=total=met=0.
        for s in range(STEPS if block else 0):
            pos=((block-1)*STEPS+s)%HORIZON
            if pos==0:env=Roll(rng.integers(10**9))
            x=tensor(env.x)
            a=act(actor,x,.12*(1-block/BLOCKS)+.012)
            arr=a.cpu().numpy()
            n=np.rint(env.x[:,:,73]*K).astype(int)
            ids,d,k=np.where(np.arange(K)<n[:,:,None])
            r,h=env.step(arr)
            reward+=float(r.sum());total+=int((n>0).sum());met+=int(h.sum())
            np.add.at(corr,(env.mapping[ids,d,k],d),1./n[ids,d])
            buf.add(x,a,tensor(env.x),tensor(r),float(pos==HORIZON-1))
            if buf.size>=BATCH:stats.append(update())
        if block and block%5==0:
            np.fill_diagonal(corr,0)
            idx=np.argsort(-corr,axis=1)[:,2:]
            corr[np.arange(N)[:,None],idx]=0
            mass=corr.sum(1)
            mix=.05*corr/np.maximum(1.e-12,mass[:,None])
            mix+=np.diag(1-mix.sum(1))
            shares+=int((corr>0).sum())
            W=tensor(mix.astype(np.float32))
            with torch.no_grad():
                for p in actor.layers.parameters():p.copy_((W@p.flatten(1)).reshape_as(p))
            corr.fill(0)
        if block:
            loss,objective,td=torch.stack(stats).mean(0).tolist() if stats else (None,)*3
            block_rows.append(dict(block=block,updates=updates,utility=reward/total,on=met/total,
                 critic_loss=loss,actor_loss=objective,mean_abs_td=td,active=int(total)))
        if block%CHECK==0:
            row=assess(actor,VAL)
            row.update(block=block,updates=updates,seconds=time.perf_counter()-start)
            value=row['raw_utility']
            if value>score:
                score=value
                chosen=block
                sha=export(actor,seed,chosen)
            if block==0:export(actor,f'initial_{seed}',block)
            records.append(row)
            print(seed,row,flush=True)
            obj=dict(seed=seed,validation_seed=VAL,selected=chosen,score=score,sha256=sha,
                     validation=records,transitions=block*STEPS*B,updates=updates,
                     peer_contributions=shares,weights=buf.weights.tolist(),
                     seconds=time.perf_counter()-start,device=device,torch=str(torch.__version__),
                     graph=bool(fast),peak_bytes=torch.cuda.max_memory_allocated() if device=='cuda' else None)
            (LOG/f'{seed}.json').write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
            if block:
                with (LOG/f'{seed}.csv').open('w') as f:
                    w=csv.DictWriter(f,fieldnames=list(block_rows[0]),lineterminator='\n')
                    w.writeheader();w.writerows(block_rows)
    export(actor,f'last_{seed}',BLOCKS)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('seed',type=int,choices=SEEDS)
    args=p.parse_args()
    train(args.seed)
