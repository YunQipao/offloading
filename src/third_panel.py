"""Additional stress check. Select disjoint 2012 days away from both prior panels."""
from datetime import date
import csv, sys, json
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
from holdout import records, midpoint, encode, FIRST_SHA

def make(source, target):
    profiles={}
    with ZipFile(source) as z:
        daily={x['dteday']:(int(x['cnt']),int(x['workingday'])) for x in records(z,'day.csv')}
        for x in records(z,'hour.csv'):
            day=x['dteday']
            profiles.setdefault(day,{})[int(x['hr'])]=int(x['cnt'])
    assert all(sum(v.values())==daily[d][0] for d,v in profiles.items())
    dates=sorted(d for d,h in profiles.items() if d.startswith('2012-') and len(h)==24)
    a=midpoint(dates)
    b=midpoint([d for d in dates if d not in a])
    assert sha256(encode(a,7200,daily,profiles)).hexdigest()==FIRST_SHA
    assert sha256(encode(b,7300,daily,profiles)).hexdigest()=='e69dca02688ff4f62637a2cb040b6cf5f2a7cee5b3416461953465ec16f87a10'
    def gap(d):
        return min(abs((date.fromisoformat(d)-date.fromisoformat(t)).days) for t in a+b)
    candidates=[d for d in dates if gap(d)>=4]
    c=midpoint(candidates)
    assert len(set(a+b+c))==90
    data=encode(c,7400,daily,profiles)
    with open(target,'xb') as f: f.write(data)
    print(json.dumps(dict(candidates=len(candidates),distinct=len(c),months=len(set(d[:7] for d in c)),
                          gap_days=min(map(gap,c)),workdays=sum(daily[d][1] for d in c),sha256=sha256(data).hexdigest())))
if __name__=='__main__':
    if not __debug__: raise RuntimeError('Enable checks')
    make(*sys.argv[1:])
