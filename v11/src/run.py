import gzip,csv,io,hashlib,subprocess,random,time,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
arms="adaptive direct guard edf none he zhu heft edfeft".split()
arms+=[name+'_'+stage for name in ['hecache','zhucache','amadeo'] for stage in
       ['native','adm','reuse','dup','fallback','all','onlyreuse','onlydup']]
arms+="greedy edfraw lpt spt lax moore dynamic pack both safe hybrid edf_nomerge both_nomerge edf_nocopy both_nocopy".split()
arms+="adaptive_off adaptive_fast adaptive_lfu adaptive_density adaptive_nogate adaptive_nocopy adaptive_nogroup adaptive_nomerge".split()
def run(case):
    seed,b,r=case
    order=arms.copy()
    random.Random(31001*seed+31*b+r).shuffle(order)
    args=['bin/sim/bench',str(seed),str(b),str(r),'60','50','0','16','0',*order]
    data=subprocess.check_output(args,text=True)
    rows=list(csv.DictReader(io.StringIO(data)))
    assert len(rows)==len(arms) and len({a['hash'] for a in rows})==1
    ref=next(x['flags'] for x in rows if x['arm']=='adaptive')
    for row in rows:
        f=row.pop('flags')
        assert len(f)==int(row['n']) and f.count('1')==int(row['good']) and f.count('x')==int(row['rejected'])
        assert int(row['extra'])*5<=int(row['ind'])
        row['gain']=sum(x=='1' and y!='1' for x,y in zip(f,ref))
        row['loss']=sum(x!='1' and y=='1' for x,y in zip(f,ref))
        row['fingerprint']=hashlib.sha256(f.encode()).hexdigest()
    return rows
if __name__=='__main__':
    jobs=[(seed,b,r) for seed in range(51200,51230) for b in [10,25,100] for r in [2,6,0,-4]]
    with ThreadPoolExecutor(int(os.getenv('JOBS','5'))) as pool:
        with gzip.open('results/sim.csv.gz','wt',newline='') as f:
            for i,rows in enumerate(pool.map(run,jobs)):
                if i==0:
                    w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
                    w.writeheader()
                w.writerows(rows)
                if i%30==29:print(i+1,time.ctime(),flush=True)
