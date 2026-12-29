"""Check the release, including the links to the parent simulator."""
from pathlib import Path
from hashlib import sha256
import json
from build import headers

def check():
    def sha(p): return sha256(Path(p).read_bytes()).hexdigest()
    entries={}
    for line in Path('SHA256SUMS').read_text().splitlines():
        digest,path=line.split('  ',1)
        assert path not in entries and sha(path)==digest,path
        entries[path]=digest
    headers()
    for panel in ['guard','cache','hold']:
        for path,digest in json.loads(Path('results',panel+'.json').read_text())['sha256'].items():
            if path.startswith(('src/','bin/include/')) or path=='protocol.json':
                assert sha(path)==digest,path
    print('Verified',len(entries),'files and generated v4 headers')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    check()
