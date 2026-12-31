import gzip,csv,io,hashlib,subprocess,random,time,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
arms="swift swift_first swift_full swift_single swift_nogate swift_nomerge swift_off hecache_aligned swift_nocopy swift_fast lite lite_single lite_nogate lite_nocopy lite_nomerge lite_off lite_fast one direct shared adaptive edf greedy heft edfeft".split()
arms+=[name+'_'+stage for name in ['hecache','zhucache','amadeo'] for stage in
       ['native','adm','reuse','dup','fallback','all','eft']]
def run(case):
    seed,b,r,q,share=case
    order=arms.copy() if (q,share)==(5,60) else 'swift shared lite hecache_aligned hecache_native zhucache_native amadeo_native hecache_all zhucache_all amadeo_all heft'.split()
    random.Random(31001*seed+31*b+r).shuffle(order)
    args=['bin/sim/bench',str(seed),str(b),str(r),str(share),'50','0','16','0',*order]
    data=subprocess.check_output(args,text=True,env=dict(os.environ,MC=str(q)))
    rows=list(csv.DictReader(io.StringIO(data)))
    assert len(rows)==len(order) and len({a['hash'] for a in rows})==1
    ref=next(x['flags'] for x in rows if x['arm']=='swift')
    for row in rows:
        row['mc']=q; f=row.pop('flags')
        assert len(f)==int(row['n']) and f.count('1')==int(row['good']) and f.count('x')==int(row['rejected'])
        assert int(row['extra'])*5<=int(row['ind'])
        row['gain']=sum(x=='1' and y!='1' for x,y in zip(f,ref))
        row['loss']=sum(x!='1' and y=='1' for x,y in zip(f,ref))
        row['fingerprint']=hashlib.sha256(f.encode()).hexdigest()
    return rows
if __name__=='__main__':
    jobs=[(seed,b,r,5,60) for seed in range(53100,53130) for b in [10,25,100] for r in [2,6,0,-4]]
    jobs += [(i,b,-4,q,h) for i in range(53100,53112) for b in [10,25] for q,h in [(1,60),(25,60),(5,0),(5,95)]]
    with ThreadPoolExecutor(int(os.getenv('JOBS','5'))) as pool:
        with gzip.open('results/sim.csv.gz','wt',newline='') as f:
            for i,rows in enumerate(pool.map(run,jobs)):
                if i==0:
                    w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
                    w.writeheader()
                w.writerows(rows)
                if i%30==29:print(i+1,time.ctime(),flush=True)
