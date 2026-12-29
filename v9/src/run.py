"""Run on Linux in v9; each record is uniquely paired by input."""
import os,gzip,json,hashlib,time,itertools,random,subprocess,csv,io,sys,concurrent.futures as futures
from pathlib import Path
P=json.loads(Path('protocol.json').read_text())
def specs(panel):
    def add(seed,bw,rate,methods,share=60,input=50,tier=0,frames=16,lag=0):
        return [seed,bw,rate,share,input,tier,frames,lag,methods.split()]
    if panel in ('pilot','main'):
        for s,b,r in itertools.product(range(35000,35002) if panel=='pilot' else range(*P['seed_range']),P['mbps'],P['rates']):
            yield add(s,b,r,P['arms'])
    if panel=='gate':
        for s,b,r in itertools.product(range(36100,36116),[10,25,100],[2,6,10,-4]):
            yield add(s,b,r,'direct adaptive group port none direct_keep adaptive_keep group_keep port_keep none_keep',frames=8)
    if panel=='shift':
        for s,b,r in itertools.product(range(36200,36216),[10,100],[6,-4]):
            for share,inp,tier in [(60,50,0),(0,50,0),(100,50,0),(-1,50,0),(60,0,0),(60,200,0),(60,50,-3),(60,50,4)]:
                yield add(s,b,r,'adaptive direct group port joint fit2',share,inp,tier,frames=10)
    if panel=='cache':
        for s,b,r in itertools.product(range(36300,36316),[10,25,100],[6,-4]):
            yield add(s,b,r,'adaptive direct adaptive_fast direct_fast adaptive_off direct_off joint joint_fast joint_off')
    if panel=='time':
        for s,b,r in itertools.product(range(36400,36412),[10,100],[2,6,-4]):
            for lag in (1,10):
                yield add(s,b,r,'direct adaptive joint fit2 group port',frames=10,lag=lag)
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def one(task):
    idx,o=task
    while Path('runs/pause').exists():time.sleep(3)
    args=o[-1].copy();random.Random(895*idx+o[0]).shuffle(args)
    r=subprocess.run(['bin/bench',*map(str,o[:-1]),*args],capture_output=True,text=True)
    assert not r.returncode,(o,r.stderr)
    rows=list(csv.DictReader(io.StringIO(r.stdout)))
    assert len(rows)==len(args)*(2 if o[-2] else 1)
    assert len({z['hash'] for z in rows})==1
    for z in rows:
        f=z.pop('flags');assert len(f)==int(z['n']) and f.count('1')==int(z['good']) and f.count('x')==int(z['rejected'])
        assert int(z['extra'])*5<=int(z['ind'])
        z['case']=idx;z['check']=hashlib.sha256(f.encode()).hexdigest()[:16]
        z['_f']=f
    for label in ['adaptive','joint']:
        refs={z['lag']:z['_f'] for z in rows if z['arm']==label}
        for z in rows:
            a=z['_f'];b=refs.get(z['lag'],a)
            z['won_'+label]=sum(x=='1' and y!='1' for x,y in zip(b,a))
            z['lost_'+label]=sum(y=='1' and x!='1' for x,y in zip(b,a))
    for z in rows:del z['_f']
    return rows
def run(panel):
    d=Path('results');d.mkdir(exist_ok=True)
    f=d/(panel+'.csv.gz')
    workers=1 if panel=='time' else int(os.environ.get('JOBS','4'))
    jobs=list(enumerate(specs(panel)));assert jobs
    t=time.time();print('start',panel,len(jobs),time.ctime())
    sources={str(q):digest(q) for q in [Path('protocol.json'),Path('src/build.py'),Path('src/run.py'),Path('bin/bench'),Path('bin/policy.hpp'),*sorted(Path('src').glob('*.hpp')),Path('src/bench.cpp')]}
    rows=[]
    with futures.ThreadPoolExecutor(workers) as pool:
        for i,v in enumerate(pool.map(one,jobs)):
            rows.extend(v)
            if i%50==49:print(panel,i+1,round(time.time()-t,1))
    with gzip.open(f,'wt',newline='') as z:
        w=csv.DictWriter(z,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(rows)
    (d/(panel+'.json')).write_text(json.dumps(dict(panel=panel,cases=len(jobs),rows=len(rows),workers=workers,
        inputs=sum(int(r['n']) for r in rows if r['arm']=='direct' and r['lag']=='0'),sha256=digest(f),sources=sources),indent=2)+'\n')
    print('finished',panel,len(rows),round(time.time()-t,1))
if __name__=='__main__':
    for x in sys.argv[1:]:run(x)
