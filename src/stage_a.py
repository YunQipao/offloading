"""GPS order preserved. Only derived counts leave the server."""
from pathlib import Path
import math,sys,hashlib,json,csv
import numpy as np
from multiprocessing import Pool
P=json.loads((Path(__file__).resolve().parents[1]/'protocol.json').read_text())
A=P['A']
def worker(args):
    seed,src,root=args
    trace=np.load(src)
    rng=np.random.default_rng(seed)
    off=int(rng.integers(0,len(trace['sec'])-9999))
    sl=slice(off,off+10000)
    sec=trace['sec'][sl].astype('int64')
    site=trace['site'][sl].astype('int64')
    app=rng.integers(0,5,len(site))
    k=rng.integers(6,11,len(site))
    u=rng.gumbel(size=(len(k),25))
    rights=(rng.random((len(k),10))<.30)&(rng.random((len(k),10))<.80)
    rr=[]
    for z in A['zipf']:
        rank=np.argsort(z*np.log(np.arange(1,26))[None,:]-u,axis=1)[:,:10]
        assert not np.any(np.diff(np.sort(rank,axis=1),axis=1)==0)
        if z in (0,1,2):
            # First 5000 are used by the main comparisons; 10000 permit load checks.
            rec=np.column_stack((sec,site,app,k,rank,rights)).astype('<i4')
            rec.tofile(root/'private'/f'a_{seed}_{z}.bin')
    return off

def main(path,out,workers):
    out=Path(out)
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==P['trace_sha256']
    out.mkdir(exist_ok=False,parents=True)
    (out/'private').mkdir()
    with Pool(workers) as pool:
        data=pool.map(worker,[(s,path,out) for s in P['seeds']])
    info=dict(seeds=len(data),windows=len(set(data)),records=10000,used=5000)
    (out/'complete.json').write_text(json.dumps(info,indent=2))
    print(info)
if __name__=='__main__':main(sys.argv[1],sys.argv[2],int(sys.argv[3]))
