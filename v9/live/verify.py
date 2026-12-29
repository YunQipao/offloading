"""Check immutable inputs and rebuild all descriptive outputs without replaying elapsed time."""
import gzip,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
where=Path(sys.argv[1]) if len(sys.argv)>1 else Path("results")
def digest(src):
    return hashlib.sha256(src.read_bytes()).hexdigest()
for line in (where/'inputs.sha256').read_text().splitlines():
    expected,what=line.split()
    if what=='tmp/corpus':
        s=hashlib.sha256()
        for case in ['Main','Budget','Transfer']:
            with gzip.open('../../v7/results/'+case+'_scores.csv.gz','rb') as f:s.update(f.read())
        got=s.hexdigest()
    else:got=digest(Path(what))
    assert expected==got,what
a=json.loads((where/'audit.json').read_text())
for item,value in a['raw_sha256'].items():
    assert digest(where/item)==value,item
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run([sys.executable,'-B','analyze.py',str(where),'--output',tmp,
                    '--first',str(a['first']),'--seeds',str(a['seeds'])],check=True)
    for f in Path(tmp).iterdir():
        assert f.read_bytes()==(where/f.name).read_bytes(),f.name
print('PASS calibration, raw logs, inputs, code and rebuilt summaries')
