"""Collect only numerical tables and provenance. Do not distribute raw inputs or bitsets."""
from pathlib import Path
import gzip
import shutil
import json

def pack():
    out=Path('results')
    out.mkdir(exist_ok=True)
    for stem,total in [('scores',510),('pairs',510),('updates',60)]:
        header=None
        paths=[p for root in ['Cache','Guard','Hold'] for p in sorted(Path('runs',root).glob(stem+'_*.csv'))]
        assert len(paths)==total
        with gzip.GzipFile(filename=str(out/(stem+'.csv.gz')),mode='wb',mtime=0) as f:
            for p in paths:
                with p.open('rb') as inp:
                    line=inp.readline()
                    if header is None:
                        header=line
                        f.write(line)
                    assert line==header
                    shutil.copyfileobj(inp,f)
    for s in ['Guard','Cache','Hold']:
        shutil.copyfile('runs/'+s+'/complete.json',out/(s.lower()+'.json'))
    for name in ['observed.json','observed.csv','ci.csv','ci_days.csv','windows.csv','sql.csv']:
        shutil.copyfile('runs/Real/'+name,out/name)
    for name in ['redcheck.csv','audit.json']:
        shutil.copyfile('checks/'+name,out/name)
    if Path('runs/Real/sql_extra.csv').exists():
        shutil.copyfile('runs/Real/sql_extra.csv',out/'sql_extra.csv')
    if Path('checks/real_audit.json').exists():
        shutil.copyfile('checks/real_audit.json',out/'real_audit.json')
        shutil.copyfile('runs/Real/ci_pairs.csv',out/'ci_pairs.csv')
    assert set(json.loads((out/'audit.json').read_text()))=={'Cache','Guard','Verify'}

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    pack()
