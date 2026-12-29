"""Verify the released artifacts and the generated runtime headers."""
from pathlib import Path
import hashlib,json
from build6 import build_headers
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    paths=set()
    for line in Path('SHA256SUMS').read_text().splitlines():
        digest,p=line.split('  ',1)
        assert p not in paths and sha(p)==digest,p
        paths.add(p)
    build_headers()
    for name in ['Guard','Joint','Extra','Confirm','Stress']:
        for p,h in json.loads(Path('results',name+'_run.json').read_text())['sha256'].items():
            if not p.startswith('bin/') or p.startswith('bin/include/'):
                assert sha(p)==h,p
    print(len(paths),'published files and generated headers verified')
