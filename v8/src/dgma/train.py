"""Chen et al. DGMA on TOP2's common fork-join jobs. Run from v8/."""
import argparse, time, json, hashlib, copy, ctypes, csv
from pathlib import Path
import numpy as np
import torch
from torch import nn

N,D,A,H,K=10,75,110,16,10
B=16
REPLAY=5000
BATCH=256
EPOCH=300
STEPS=8
SEEDS=(50101,50102,50103)
ROOT=Path('runs/dgma')
ROOT.mkdir(exist_ok=True,parents=True)
transition=ctypes.CDLL(str((ROOT/'env.so').absolute())).transition
transition.argtypes=[ctypes.c_int]+[ctypes.c_void_p]*5
transition.restype=None
device='cuda' if torch.cuda.is_available() else 'cpu'

class FEDG(nn.Module):
    """Algorithm 1, reverse order virtual sink -> blocks -> virtual source."""
    def __init__(self):
        super().__init__()
        self.initial=nn.Linear(2,H)
        self.priority=nn.Linear(1,H,bias=False)
        self.cells=nn.ModuleList([nn.GRUCell(H,H) for _ in range(2)])
        self.att=nn.Parameter(torch.randn(2,2*H+1)*.1)
        self.read=nn.Linear(3*H,H)

    def forward(self,x):
        y=x.reshape(-1,D)
        mask=y[:,:K]>0
        a=self.initial(torch.stack([y[:,:K],y[:,K:2*K]],-1))
        blocks=torch.tanh(a+self.priority(y[:,2*K:3*K,None]))
        source=sink=self.initial.bias.tanh().expand(len(y),-1)
        states=[source]
        for cell,w in zip(self.cells,self.att):
            sink=cell(torch.zeros_like(sink),sink)
            # A block has a single predecessor in the reversed graph.
            blocks=cell(sink[:,None].expand(-1,K,-1).reshape(-1,H),
                        blocks.flatten(0,1)).view(-1,K,H)
            z=blocks@w[H:2*H]+(source@w[:H])[:,None]+y[:,K:2*K]*w[-1]
            alpha=(z.masked_fill(~mask,-1e6)).softmax(-1)*mask
            source=cell((alpha[...,None]*blocks).sum(1),source)
            states.append(source)
        return self.read(torch.cat(states,-1)).view(*x.shape[:-1],H)

class Dense(nn.Module):
    """Independent parameters for each agent, vectorized over all agents."""
    def __init__(self,a,b):
        super().__init__()
        self.w=nn.Parameter(torch.empty(N,a,b).uniform_(-a**-.5,a**-.5))
        self.b=nn.Parameter(torch.zeros(N,1,b))
    def forward(self,x):
        return torch.baddbmm(self.b,x,self.w)

class Actor(nn.Module):
    def __init__(self):
        super().__init__()
        self.g=FEDG()
        self.layers=nn.Sequential(Dense(D+H,512),nn.ReLU(),Dense(512,256),nn.ReLU(),Dense(256,A))
    def forward(self,x):
        u=self.layers(torch.cat([x,self.g(x)],-1)).tanh()
        return u

def mask(x,a):
    return a*(torch.cat([x[:,:,:10].repeat_interleave(N,dim=-1),x[:,:,:10]],-1)>0)

class Critic(nn.Module):
    def __init__(self):
        super().__init__()
        # Separate main/target central critics, conditioned on all joint observations/actions.
        self.layers=nn.Sequential(Dense((D+A)*N,128),nn.ReLU(),Dense(128,64),nn.ReLU(),Dense(64,1))
    def forward(self,x,a,actors=False):
        joint=torch.cat((x,a),-1).unsqueeze(0).expand(N,-1,-1,-1)
        if actors:
            diag=torch.eye(N,device=device)[:,None,:,None]
            joint=joint.detach()+(joint-joint.detach())*diag
        return self.layers(joint.flatten(-2)).squeeze(-1).t()

class Roll:
    def __init__(self,seed,b=B,mode=None):
        rng=self.rng=np.random.default_rng(seed)
        self.b=b
        self.f=rng.integers(3000,7501,size=(b,N))
        self.bw=rng.choice([5.,10.,25.,100.],size=b)
        self.buckets=np.zeros((b,N*2),np.float64)
        self.load=rng.uniform(.12,.52,(b,1))
        self.raw=np.full(b,mode) if mode is not None else np.arange(b)%2
        self.rel=(np.arange(N)[:,None]+np.arange(N))%N
        self.x=self.gen()
    def gen(self):
        b=self.b
        q=self.rng
        n=q.integers(6,11,(b,N))*(q.random((b,N))<self.load)
        mask=np.arange(K)<n[:,:,None]
        x=np.zeros((b,N,D),np.float32)
        mc=q.integers(200,601,mask.shape)*mask
        x[:,:,:10]=mc/600
        x[:,:,10:20]=q.integers(140,261,mask.shape)*mask/260
        x[:,:,20:30]=(2+mc/np.maximum(mc.max(axis=2,keepdims=True),1))*mask/3
        f=self.f[:,self.rel]
        cpu=self.buckets[:,self.rel]
        wire=1.6/self.bw[:,None,None]
        away=np.arange(N)>0
        x[:,:,30:40]=f/8000
        x[:,:,40:50]=np.minimum(3.,cpu)
        x[:,:,50:60]=np.minimum(3.,cpu+400/f+away*(.02+wire))
        x[:,:,60:70]=np.minimum(3.,away*(self.buckets[:,N:,None]+wire))
        x[:,:,71]=mc.sum(2)/self.f
        x[:,:,70]=np.minimum(3.,x[:,:,71]*q.choice([1.1,1.5,1.9],(b,N)))
        x[:,:,72]=10/self.bw[:,None]
        x[:,:,73]=n*.1
        x[:,:,74]=self.raw[:,None]
        return x
    def step(self,a):
        a=np.ascontiguousarray(a,np.float32)
        r=np.zeros((self.b,N*2),np.float32)
        self.mapping=np.zeros((self.b,N,K),np.int32)
        transition(self.b,self.x.ctypes.data,a.ctypes.data,r.ctypes.data,self.buckets.ctypes.data,self.mapping.ctypes.data)
        self.buckets=np.maximum(0,self.buckets-.2)
        self.x=self.gen()
        return r[:,:N],r[:,N:]

class Replay:
    def __init__(self):
        def zeros(*s):
            return torch.zeros(*s,device=device)
        self.size=self.idx=0
        self.values=[zeros(REPLAY,N,d) for d in (D,A,D)]+[zeros(REPLAY,N),zeros(REPLAY)]
        self.metric=zeros(REPLAY,N,3)
        self.count=zeros(REPLAY,N)
        self.weights=torch.ones(N,3,device=device)/3
        self.history=[]
    def add(self,x,a,y,r,stop):
        i=(self.idx+torch.arange(len(r),device=device))%REPLAY
        for u,v in zip(self.values,[x,a,y,r,stop]):
            u[i]=v
        self.count[i]=0.
        self.metric[i]=torch.stack([torch.ones_like(r),x[:,:,20:30].sum(-1),r.sigmoid()],2)
        self.idx=(self.idx+len(r))%REPLAY
        self.size=min(self.size+len(r),REPLAY)
        avg=r.mean(0)
        self.gain=avg-(torch.stack(self.history).mean(0) if self.history else avg)
        self.history=(self.history+[avg])[-20:]
    def sample(self):
        m=self.metric[:self.size]
        norm=m/m.sum(0).clamp_min(1e-9)
        priority=(1-self.count[:self.size].tanh())*(norm*self.weights).sum(2)
        p=.10/self.size+.90*priority/priority.sum(0,keepdim=True).clamp_min(1e-15)
        # Mixture to keep joint observations/actions aligned in the central critic.
        self.draw=i=torch.multinomial(p.mean(1),BATCH,replacement=True)
        self.count.index_add_(0,i,torch.ones(BATCH,N,device=device))
        eff=self.gain[:,None]*norm[i].sum(0)/priority[i].sum(0)[:,None].clamp_min(1e-7)
        self.weights=(self.weights.log()+.001*eff.clamp(-10,10)).softmax(-1)
        return [a[i] for a in self.values]

def tensor(x):
    return torch.as_tensor(x,device=device)
@torch.no_grad()
def act(actor,x,std):
    z=actor(x.transpose(0,1)).transpose(0,1)
    return mask(x,(z+std*torch.randn_like(z)).clamp(-1,1)) if std else mask(x,z)

@torch.no_grad()
def evaluation(actor,seed):
    env=Roll(seed,256)
    total=np.zeros((2,3))
    for step in range(STEPS):
        enabled=env.x[:,:,73]>0
        a=act(actor,tensor(env.x),0).cpu().numpy()
        r,h=env.step(a)
        for m in range(2):
            total[m]+=[arr[m::2].sum() for arr in (enabled,r,h)]
    return (total[:,1:]/total[:,:1]).ravel()

def export(actor,seed,epoch):
    f=ROOT/f'{seed}.bin'
    with f.open('wb') as w:
        def add(x):
            x.detach().cpu().contiguous().numpy().astype('<f4').tofile(w)
        w.write(b'DGMAv801')
        g=actor.g
        for u in [g.initial.weight,g.initial.bias,g.priority.weight,g.att]:
            add(u)
        for cell in g.cells:
            for u in cell.parameters():
                add(u)
        add(g.read.weight)
        add(g.read.bias)
        for layer in actor.layers[::2]:
            add(layer.w)
            add(layer.b)
    return hashlib.sha256(f.read_bytes()).hexdigest()

def train(seed):
    t0=time.perf_counter()
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed+1000)
    actor=Actor().to(device)
    critic=Critic().to(device)
    at=copy.deepcopy(actor).requires_grad_(False)
    ct=copy.deepcopy(critic).requires_grad_(False)
    opta=torch.optim.Adam(actor.parameters(),lr=1e-4)
    optc=torch.optim.Adam(critic.parameters(),lr=1e-4)
    buf=Replay()
    corr=np.zeros((N,N))
    shares=0
    score=-np.inf
    records=[]
    for epoch in range(EPOCH+1):
        loss=[]
        episode=[]
        env=Roll(rng.integers(10**9))
        for s in range(STEPS if epoch else 0):
            x=tensor(env.x)
            a=act(actor,x,.12*(1-epoch/EPOCH)+.012)
            arr=a.cpu().numpy()
            # Eq. 41. The virtual sink at d has n_d predecessors.
            n=np.rint(env.x[:,:,73]*K).astype(int)
            ids,d,k=np.where(np.arange(K)<n[:,:,None])
            # For the projected decoder, collect the actual mapping below via env.so.
            r,h=env.step(arr)
            episode.append(r.sum()/max(1,len(ids)))
            np.add.at(corr,(env.mapping[ids,d,k],d),1./n[ids,d])
            buf.add(x,a,tensor(env.x),tensor(r),float(s==STEPS-1))
            if buf.size< BATCH: continue
            x,a,y,r,done=buf.sample()
            with torch.no_grad():
                target=r+.95*ct(y,act(at,y,0))*(1.-done[:,None])
            err=critic(x,a)-target
            with torch.no_grad():
                buf.metric[buf.draw,:,0]=err.abs()
            l=err.square().mean()
            optc.zero_grad(set_to_none=True)
            l.backward()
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
            loss.append(l.detach())
        if epoch and epoch%5==0:
            np.fill_diagonal(corr,0)
            # Select two most strongly linked peers. Disconnected rows keep their own model.
            idx=np.argsort(-corr,axis=1)[:,2:]
            corr[np.arange(N)[:,None],idx]=0
            mass=corr.sum(1)
            mix=.05*corr/np.maximum(1.e-12,mass[:,None])
            mix+=np.diag(1-mix.sum(1))
            shares+=int((corr>0).sum())
            W=tensor(mix.astype(np.float32))
            with torch.no_grad():
                for p in actor.layers.parameters():
                    p.copy_((W@p.flatten(1)).reshape_as(p))
            corr.fill(0)
        if epoch%20==0:
            ex,eh,rx,rh=evaluation(actor,60001)
            # The primary and sole selection criterion is raw validation utility.
            value=rx
            if value>score:
                score=value
                best=copy.deepcopy(actor)
                chosen=epoch
            row=dict(epoch=epoch,utility=float(np.mean(episode)) if episode else None,
                loss=float(torch.stack(loss).mean()) if loss else None,raw_utility=rx,
                raw_on=rh,enh_utility=ex,enh_on=eh,seconds=time.perf_counter()-t0)
            records.append(row)
            print(seed,row,flush=True)
    test=evaluation(best,60002)
    sha=export(best,seed,chosen)
    obj=dict(seed=seed,val_seed=60001,test_seed=60002,epoch=chosen,score=score,
             validation=records,selection='max raw validation utility',
             heldout=dict(zip(['enh_utility','enh_on','raw_utility','raw_on'],test)),
             shares=shares,weights=buf.weights.tolist(),hash=sha,
             seconds=time.perf_counter()-t0,device=device,torch=str(torch.__version__),
             peak_bytes=torch.cuda.max_memory_allocated() if device=='cuda' else None)
    (ROOT/f'{seed}.json').write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
    # Numeric parity vectors. Each agent has one distinct integer-valued fixture.
    env=Roll(60003,2)
    env.load[:]=1.
    env.x=env.gen()
    pred=act(best,tensor(env.x),0).cpu().numpy()
    with (ROOT/f'{seed}.oracle').open('wb') as w:
        env.x.tofile(w)
        pred.tofile(w)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('seed',type=int,choices=SEEDS)
    args=parser.parse_args()
    torch.set_num_threads(1)
    train(args.seed)
