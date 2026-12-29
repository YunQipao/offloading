"""Compare a previous run on the same inputs after the FIFO counter correction."""
import csv,sys,json,filecmp
from pathlib import Path
def compare(a,b):
    stats={}
    for panel in ['Guard','Joint']:
        total=0
        for p in sorted((a/'runs'/panel/'private').glob('*.u16')):
            assert filecmp.cmp(p,b/p.relative_to(a),shallow=False)
            total+=p.stat().st_size//2
        stats[panel]=total
        assert total==(2143440 if panel=='Guard' else 2790720)
        for p in sorted((a/'runs'/panel).glob('*.csv')):
            q=b/p.relative_to(a)
            if p.name.startswith('pairs'):
                assert filecmp.cmp(p,q,shallow=False)
                continue
            def read(path):
                with path.open() as f:
                    return [{k:v for k,v in r.items() if k not in ('direct_wait_us','peak_wait_us','us_job')} for r in csv.DictReader(f)]
            assert read(p)==read(q),p
    print(json.dumps(stats))
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    compare(*map(Path,sys.argv[1:]))
