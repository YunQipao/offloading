"""Negative tests on throwaway copies. Never alter recorded observations."""
from pathlib import Path
import json,shutil,subprocess,sys,tempfile
import pandas as pd
raw=Path(sys.argv[1]) if len(sys.argv)>1 else Path('results')
meta=json.loads((raw/'audit.json').read_text())
cases=[('batches','on_time',1),('batches','reject',1),('trials','bg_bytes',1),
       ('trials','query_n',-1),('trials','peak_bytes',96001),('requests','due_us',1)]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'copy'
    shutil.copytree(raw,root)
    cmd=[sys.executable,'-B','analyze.py',str(root),'--first',str(meta['first']),'--seeds',str(meta['seeds'])]
    subprocess.run(cmd,check=True)
    for table,column,change in cases:
        path=root/(table+'.csv')
        df=pd.read_csv(path)
        df.loc[0,column]+=change
        df.to_csv(path,index=False)
        p=subprocess.run(cmd,capture_output=True,text=True)
        assert p.returncode and 'AssertionError' in p.stderr,(column,p.stderr)
        shutil.copyfile(raw/path.name,path)
print('PASS rejected all',len(cases),'corrupted log copies')
