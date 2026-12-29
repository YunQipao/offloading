"""Validate the published files, build provenance and paired counts without input data."""
import hashlib
from pathlib import Path
import json
import csv
import gzip


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def verify():
    items=0
    for line in Path('SHA256SUMS').read_text().splitlines():
        h,p=line.split('  ',1)
        assert sha(p)==h,p
        items+=1
    runs=json.loads(Path('results/runs.json').read_text())
    provenance=[v['sha256'] for v in runs.values() if 'sha256' in v]
    provenance.append(json.loads(Path('results/limits.json').read_text())['sources'])
    for files in provenance:
        for p,h in files.items():
            if not p.startswith('bin/'):
                assert sha(p)==h,p
    comparisons=0
    for table,pairs in [('methods','pairs'),('limits','limit_pairs')]:
        def read(name):
            with gzip.open('results/'+name+'.csv.gz','rt',newline='') as f:
                yield from csv.DictReader(f)
        records={}
        for x in read(table):
            i=(x['tag'],x['seed'],x['env'],x['method'])
            assert i not in records and 0<=int(x['on_time'])<=int(x['n'])
            records[i]=x
        for x in read(pairs):
            k=(x['tag'],x['seed'],x['env'])
            a,b=records[k+(x['new'],)],records[k+(x['reference'],)]
            assert a['hash']==b['hash'] and a['n']==b['n']==x['n']
            assert int(a['on_time'])-int(b['on_time'])==int(x['net'])==int(x['rescued'])-int(x['harmed'])
            comparisons+=1
    print('Verified',items,'files and',comparisons,'paired results')


if __name__=='__main__':
    if not __debug__: raise RuntimeError("Assertions required")
    verify()
