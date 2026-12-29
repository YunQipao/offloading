"""Verify v8 archive and regenerate analyses, leaving the archive intact."""
from pathlib import Path
import hashlib,shutil,tempfile,sys,subprocess,os
import pandas as pd
def check_manifest():
    rows=Path('SHA256SUMS').read_text().splitlines()
    for line in rows:
        h,name=line.split('  ',1)
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==h,name
    print('All',len(rows),'v8 assets matched.')
def standalone():
    keys=['env','seed','method']
    typ={'hash':str,'flag_check':str}
    a=pd.read_csv('results/standalone.csv',dtype=typ).set_index(keys)
    b=pd.read_csv('results/main.csv.gz',dtype=typ).set_index(keys).loc[a.index]
    assert len(a)==162 and a.index.is_unique
    assert a.flag_check.equals(b.flag_check) and a.hash.equals(b.hash)
def validate():
    if not __debug__:raise RuntimeError('Python assertions must be enabled')
    check_manifest()
    standalone()
    root=Path.cwd()
    with tempfile.TemporaryDirectory() as s:
        t=Path(s)/'v8'
        # Keep the relative header generators and public v7 corpus in place.
        for version in ('src','v5','v6','v7'):
            (t.parent/version).symlink_to(root.parent/version,target_is_directory=True)
        for row in Path('SHA256SUMS').read_text().splitlines()+['  SHA256SUMS']:
            f=Path(row.split('  ',1)[1])
            (t/f).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(f,t/f)
        env=dict(os.environ)
        env.update(PATH=str(Path(sys.executable).parent)+os.pathsep+env['PATH'],
                   OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
        def run(path,cwd=t):
            subprocess.run([sys.executable,'-B',path],cwd=cwd,env=env,check=True)
        run('src/build8.py')
        run('src/analyze8.py')
        run('src/dgma/verify.py')
        run('followup/run.py')
        run('verify.py',t/'quota')
        for p in ('overload','robust'): run('analyze.py',t/p)
        subprocess.run(['bash','live/verify.sh'],cwd=t,check=True,env=env)
        os.chdir(t)
        try:check_manifest()
        finally:os.chdir(root)
    print('Recomputed v8 summaries matched.')
if __name__=='__main__':validate()
