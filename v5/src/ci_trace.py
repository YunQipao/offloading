"""Verify the selected Firefox task graph and create an ID-local private replay."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import graphlib

def prepare():
    src=Path('data/firedata/firefox.jsonl')
    data=src.read_bytes()
    sha=hashlib.sha256(data).hexdigest()
    assert sha==json.loads(src.with_name('manifest.json').read_text())['consumer_sha256']
    rows=[json.loads(line) for line in data.splitlines()]
    assert len(rows)==len({q['id'] for q in rows})
    days=sorted({q['day'] for q in rows})
    byday={d:collections.Counter() for d in days}
    chosen=[]
    targets=collections.defaultdict(set)
    refs=collections.Counter()
    producer={}
    for x in rows:
        assert x['created']<x['deadline']
        d=x['day']
        n=byday[d]
        n['all']+=1
        n[x['state']]+=1
        n['retries']+=x['runs']>1
        n['late_resolved']+=x['resolved'] is not None and x['resolved']>x['deadline']
        n['met_observed']+=x['state']=='completed' and x['resolved']<=x['deadline']
        n['h24']+=x['deadline']-x['created']==86400000
        n['all_refs']+=len(x['inputs'])
        if x['state']!='completed' or x['runs']!=1 or not x['inputs']:continue
        assert x['created']<=x['scheduled']<=x['started']<x['resolved']
        assert len(x['inputs'])==len(set(k for u,k in x['inputs']))
        for u,k in x['inputs']:
            assert u in x['deps']
            assert producer.setdefault(k,u)==u
            refs[k]+=1;targets[k].add(d)
        n['selected']+=1
        n['refs']+=len(x['inputs'])
        n['run_ms']+=x['resolved']-x['started']
        n['queue_ms']+=x['started']-x['scheduled']
        chosen.append(x)
    ix={x['id']:i for i,x in enumerate(chosen)}
    deps=[[ix[u] for u in x['deps'] if u in ix] for x in chosen]
    graphlib.TopologicalSorter(dict(enumerate(deps))).prepare()
    path=Path('runs/Real');path.mkdir(parents=True,exist_ok=True)
    Path('checks').mkdir(exist_ok=True)
    keys=['all','completed','failed','exception','met_observed','late_resolved','retries','h24','all_refs','selected','refs','run_ms','queue_ms']
    with open(path/'observed.csv','w') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['day']+keys)
        for d in days:w.writerow([d]+[byday[d][k] for k in keys])
    with open('checks/ci_input.txt','w') as f:
        print(len(chosen),max(producer)+1,file=f)
        for j,x in enumerate(chosen):
            print(x['day'],x['scheduled'],x['deadline'],x['resolved']-x['started'],len(deps[j]),*deps[j],
                  len(x['inputs']),*[k for u,k in x['inputs']],file=f)
    out=dict(clean_sha256=sha,days=len(days),replay_days=sum(bool(q['selected']) for q in byday.values()),
             sources=len(set(producer.values())),artifacts=len(refs),shared=sum(v>1 for v in refs.values()),
             cross_day=sum(len(z)>1 for z in targets.values()),internal_deps=sum(map(len,deps)),
             **{k:sum(r[k] for r in byday.values()) for k in keys})
    (path/'observed.json').write_text(json.dumps(out,indent=2)+'\n')
    print(out)

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    prepare()
