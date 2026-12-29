"""Optional comparison of equivalent replays before and after a timer-only edit."""
from pathlib import Path
import csv,sys,filecmp,json

def compare(path,other):
    counts={}
    for folder in ['Cache','Verify']:
        n=0
        for stem in ['updates','pairs','scores','private/*.u16']:
            fmt=stem+'_*.csv' if stem!='private/*.u16' else stem
            files=sorted((path/folder).glob(fmt))
            assert len(files)==(60 if folder=='Cache' else 1)
            for a in files:
                b=other/a.relative_to(path)
                if stem in ('updates','scores'):
                    skip='us_job' if stem=='scores' else 'plan_ms'
                    with a.open() as fa,b.open() as fb:
                        ra=list(csv.DictReader(fa));rb=list(csv.DictReader(fb))
                        for line in ra+rb: line.pop(skip)
                        assert ra==rb,(a,b)
                else:
                    assert filecmp.cmp(a,b,shallow=False),(a,b)
                    if a.suffix=='.u16':n+=a.stat().st_size//2
        counts[folder]=dict(checked_flags_per_policy=n,matched_non_timing_fields=True)
    print(json.dumps(counts,indent=2))

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    compare(*map(Path,sys.argv[1:]))
