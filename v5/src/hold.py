"""Post-panel validation. No new thresholds, same arrivals over three links."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess, json, hashlib, os
from build import replace, headers
from audit import panel
from collections import Counter

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    root=Path('runs/Hold')
    (root/'private').mkdir(parents=True,exist_ok=False)
    headers()
    code=Path('src/guard.cpp').read_text()
    # Change only the bandwidth of the two generators. Keep every arm.
    code=code[:code.index('// Counterexample')]
    code=replace(code,'bool external=false','int bw, bool external=false')
    code=replace(code,'n.mbps=10;', 'n.mbps=bw;')
    code=replace(code,'Replay run(seed,dir,env,n,arms());','Replay run(seed,dir,env+"_"+to_string(bw),n,arms());')
    code+="""
}
int main(int argc,char**argv){
    assert(argc==2);
    int seed=stoi(argv[1]);
    for(int bw:{5,10,25}) for(string env:{"g_dense","g_burst"})
        g5::run_input(seed,"runs/Hold",env,bw);
}
"""
    Path('bin/hold.cpp').write_text(code)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc','bin/hold.cpp','-o','bin/hold'],check=True)
    seeds=list(range(8300,8330))
    def run(s):
        subprocess.run(['bin/hold',str(s)],stdout=subprocess.DEVNULL,check=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(run,seeds))
    count=Counter()
    for seed in seeds:
        for env,n in [('g_dense',7056),('g_burst',4680)]:
            inputs=set()
            for bw in [5,10,25]:
                data=panel(root,seed,f'{env}_{bw}',count)
                assert int(data['new']['n'])==n
                inputs.add(data['new']['hash'])
            assert len(inputs)==1
    files=['src/guard.cpp','src/guard.hpp','src/hold.py','bin/hold.cpp','bin/hold','src/replay.hpp','src/build.py']
    checks={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files}
    (root/'complete.json').write_text(json.dumps(dict(seeds=seeds,sha256=checks,counts=count),indent=2)+'\n')
    print(count)
