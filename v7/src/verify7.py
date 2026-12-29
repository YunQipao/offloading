"""Verify published bytes and prior-version code, or audit local outcome masks."""
from pathlib import Path
import sys,hashlib,json
from build7 import headers

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def check_release():
    listed=set()
    for line in Path('SHA256SUMS').read_text().splitlines():
        h,f=line.split('  ',1)
        assert f not in listed and sha(f)==h,f
        listed.add(f)
    headers()
    manifests=[]
    for panel in ('Main','Budget','Transfer'):
        meta=json.loads(Path('results',panel+'_run.json').read_text())
        assert meta['panel']==panel
        manifests.append(meta['sha256'])
        for f,h in manifests[-1].items():
            if f!='bin/bench': assert sha(f)==h,f
    assert manifests[0]==manifests[1]==manifests[2]
    print('Verified',len(listed),'files and all simulator dependencies.')

def raw():
    import numpy as np
    spec=json.loads(Path('protocol.json').read_text())
    masks=sum(1<<spec['methods'].index(m) for m in ('local','merge','off'))
    refs=spec['suites']['Budget']
    n=rows=0
    for seed in range(*refs['range']):
        for load,size in refs['requests'].items():
            for bw in refs['mbps']:
                def read(tag,c):
                    p=Path(f'runs/{tag}/private/{load}_{bw}_{c}_{seed}.u16')
                    a=np.fromfile(p,dtype='<u2')
                    assert len(a)==size
                    return a&masks
                anchor=read('Main',3600)
                for c in refs['caps']:
                    assert np.array_equal(anchor,read('Budget',c))
                    n+=size*3;rows+=3
    for p in ('Main','Budget','Transfer'):
        meta=json.loads(Path('runs',p,'complete.json').read_text())
        for f,h in meta['sha256'].items():assert sha(f)==h,f
    status=dict(control_stream_pairs=rows,control_flag_pairs=n)
    Path('results/cross.json').write_text(json.dumps(status,indent=2)+'\n')
    print(status)
if __name__=='__main__':
    if not __debug__: raise RuntimeError('Keep assertions enabled')
    if sys.argv[1:]==['--private']:raw()
    elif len(sys.argv)==1:check_release()
    else:raise ValueError('expect --private or no arguments')
