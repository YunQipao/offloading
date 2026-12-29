"""Isolated, bounded process pool. Fail closed on source or binary changes."""
from pathlib import Path
import sys,json,hashlib,subprocess,itertools,platform,os
from concurrent.futures import ThreadPoolExecutor
def hashes():
    files=[Path('protocol.json'),Path('bin/bench')]
    for p,pat in [('src','*.hpp'),('src','*.cpp'),('src','*.py'),('bin/include','*'),('tests','*')]:
        files.extend(f for f in sorted(Path(p).glob(pat)) if f.is_file())
    for item in ['v5/src/build.py','v5/src/guard.hpp','v6/src/adaptive.hpp','v6/src/build6.py','v6/src/protect.hpp','v6/src/protect.py','src/zhu.hpp','src/he.hpp']:
        files.append(Path('..')/item)
    return {str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files if f.name not in ['analyze7.py','verify7.py','audit7.py']}
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use assertions')
    os.umask(0o077)
    name=sys.argv[1]
    workers=int(os.environ.get('JOBS','8'))
    spec=json.loads(Path('protocol.json').read_text())
    s=spec['suites'][name]
    dest=Path('runs',name);(dest/'private').mkdir(parents=True)
    inputs=hashes()
    tasks=list(itertools.product(range(*s['range']),s['requests'],s['mbps'],s['caps']))
    def run(args):
        seed,load,bw,cap=args
        cmd=['bin/bench',str(dest),str(seed),load,str(bw),str(cap),str(s['ttl']),*spec['methods']]
        with (dest/'private'/f'{load}_{bw}_{cap}_{seed}.log').open('wb') as log:
            subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
        return args
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i,z in enumerate(pool.map(run,tasks),1):
            if i%20==0 or i==len(tasks):print(name,i,len(tasks),z,flush=True)
    assert hashes()==inputs
    info=dict(panel=name,streams=len(tasks),jobs=workers,compiler=subprocess.check_output([os.environ.get('CXX','g++'),'--version'],text=True).splitlines()[0],python=platform.python_version(),sha256=inputs)
    (dest/'complete.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
    subprocess.run([sys.executable,'-B','src/audit7.py',name],check=True)
    if name!='Pilot':Path('results',name+'_run.json').write_bytes((dest/'complete.json').read_bytes())
