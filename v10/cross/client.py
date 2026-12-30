import sys,struct,time,bz2,statistics,os
from pathlib import Path
def remote(b):
    t=time.perf_counter()
    sys.stdout.buffer.write(struct.pack('!I',len(b))+b)
    sys.stdout.buffer.flush()
    n,c=struct.unpack('!IQ',sys.stdin.buffer.read(12))
    z=sys.stdin.buffer.read(n)
    return time.perf_counter()-t,c/1e9,z
raw=Path('bin/corpus').read_bytes()
if sys.argv[1]=='pilot':
    for size in [64,16384,65536,262144]:
        x=[remote(raw[:size])[0] for _ in range(5)]
        print(size,x,file=sys.stderr)
    sys.exit(0)
import csv,random,queue,threading,math
from time import perf_counter as now
# One serial local core and a serial, bidirectional remote RPC lane.
blocks=[raw[i:i+65536] for i in range(0,52*65536,65536)]
gold=[bz2.compress(b,compresslevel=1) for b in blocks]
def pack(b):
    t=now();z=bz2.compress(b,compresslevel=1)
    return now()-t,0,z
def serve(v):
    while True:
        rec=lanes[v].get()
        if rec is None:return
        k=rec['key']
        rec['start']=now()-origin
        elapsed,cpu,z=(remote if v else pack)(blocks[k])
        assert z==gold[k]
        rec.update(end=now()-origin,span=elapsed,worker_cpu=cpu,bytes_out=len(z))
        done.put(rec)
        lanes[v].task_done()
lanes=[queue.Queue() for _ in range(2)]
done=queue.Queue()
for i in range(2):threading.Thread(target=serve,args=(i,),daemon=True).start()
name,first,ns,steps=sys.argv[1:]
dest=Path('results')/name
dest.mkdir(parents=True,exist_ok=False)
# Shared cold prior, measured before treatment assignment.
cold=[statistics.median(pack(b)[0] for b in blocks[:32]),statistics.median(remote(b)[0] for b in blocks[:9])]
print('prior',cold,file=sys.stderr)
rng=random.Random(722)
with open(dest/'trace.csv','w') as log:
    writer=None
    for seed in range(int(first),int(first)+int(ns)):
        g=random.Random(seed)
        seq=[[(k,g.choice([.09,.125,.16])) for k in g.sample(range(52),g.choice([18,22,26]))] for _ in range(int(steps))]
        arms=['local','static','direct','guard']
        rng.shuffle(arms)
        for arm in arms:
            assert done.empty()
            pending=[[],[]];pred=[cold.copy() for _ in range(2)];dev=[[0.,0.] for _ in range(2)]
            out=[];origin=now()
            for i,jobs in enumerate(seq):
                at=i*.1
                time.sleep(max(0,origin+at-now()))
                while True:
                    try:z=done.get_nowait()
                    except queue.Empty:break
                    v=z['site'];q=z['bucket']
                    assert pending[v].pop(0) is z
                    x=min(4*cold[v],max(.35*cold[v],z['span']))
                    dev[q][v]=.8*dev[q][v]+.2*abs(pred[q][v]-x)
                    pred[q][v]=.8*pred[q][v]+.2*x
                t=now()-origin
                tail=[max(t,max([z['eta'] for z in p],default=t)) for p in pending]
                for j,(key,budget) in sorted(enumerate(jobs),key=lambda x:x[1][1]):
                    q=int(sum(map(len,pending))>=12)
                    p=pred[q] if arm in ['guard','direct'] else cold
                    ends=[tail[v]+p[v] for v in (0,1)]
                    # Protect the local queue by giving the RPC lane an early start
                    # for a loose job when the total local forecast exceeds its window.
                    v=0
                    if arm=='guard' and not pending[1] and len(jobs)*p[0]>.1 and ends[1]+dev[q][1]<=at+budget:
                        v=1
                    elif arm!='local' and ends[1]<ends[0]:v=1
                    z=dict(seed=seed,arm=arm,batch=i,j=j,key=key,at=at,due=at+budget,bucket=q,
                           site=-1,pred=p[v],eta=ends[v],start=0,end=0,span=0,worker_cpu=0,bytes_out=0)
                    out.append(z)
                    if ends[v]>at+budget:continue
                    z['site']=v;tail[v]=ends[v];pending[v].append(z);lanes[v].put(z)
            for lane in lanes:lane.join()
            while not done.empty():done.get()
            if writer is None:writer=csv.DictWriter(log,fieldnames=list(out[0]),lineterminator='\n');writer.writeheader()
            writer.writerows(out);log.flush()
            print(seed,arm,len(out),sum(z['site']==1 for z in out),sum(0<z['end']<=z['due'] for z in out),file=sys.stderr)
