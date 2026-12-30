from pathlib import Path
import json,sys,subprocess,hashlib
p=Path(sys.argv[1])
q=[json.loads(l) for l in p.read_text().splitlines()]
q=[x for x in q if x['state']=='completed' and x['runs']==1 and x['inputs'] and all(x[k]!=None for k in ['scheduled','started','resolved']) and x['created']<=x['scheduled']<=x['started']<x['resolved'] and all(k in x['deps'] for k,i in x['inputs'])]
ix={x['id']:i for i,x in enumerate(q)}
f=Path('bin/dec.txt')
with f.open('w') as out:
    print(len(q),1+max(i for x in q for k,i in x['inputs']),file=out)
    for x in q:
        a=[ix[k] for k in x['deps'] if k in ix]
        print(x['day'],x['scheduled'],x['deadline'],x['resolved']-x['started'],len(a),*a,len(x['inputs']),*[i for k,i in x['inputs']],file=out)
print(len(q),hashlib.sha256(f.read_bytes()).hexdigest())
d=Path('bin/dec')
d.mkdir(exist_ok=True)
subprocess.run(['../ci','../dec.txt'],cwd=d,check=True)
for key in ['fire','fire_days']:(Path('results')/(key+'_dec.csv')).write_bytes((d/'results'/(key+'.csv')).read_bytes())
