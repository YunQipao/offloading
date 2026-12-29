"""Rebuild per-task counts and all within-engine comparisons on the simulation host."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import he_check
import zhu_check


def read(file):
    with file.open(newline='') as f:
        return list(csv.DictReader(f))


def contract(path, keys):
    return {tuple(r[k] for k in keys): {k:v for k,v in r.items() if k!='mean_us'} for r in read(path)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--initial', type=Path, help='Optional original runs directory')
    initial=parser.parse_args().initial
    audit=Counter()
    shared=[]
    streams=[]
    for tag in ['H','A4','B4','Zhu','He','X','C','HeC','Y']:
        root=Path('runs',tag)
        obj=json.loads((root/'complete.json').read_text())
        seeds=obj['seeds']
        base={'C':6300,'HeC':6300,'X':7200,'Y':7300}.get(tag,6200)
        assert seeds==list(range(base,base+30))
        for name,h in obj['sha256'].items():
            assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==h
        for s in seeds:
            if tag in ['Zhu','He','HeC']:
                if tag=='Zhu':
                    zhu_check.check(root,s,Path('runs/A4'))
                    audit['zhu_frames']+=5600
                else:
                    he_check.check(root,s,48,Path('runs/B4' if tag=='He' else 'runs/C'))
                    audit['he_frames']+=48*6
                continue
            p=root/f'methods_{s}.csv'
            if initial and tag not in ('C','Y'):
                orig=contract(initial/tag/p.name,['env','method'])
                after=contract(p,['env','method'])
                assert all(after[k]==v for k,v in orig.items())
                audit['frozen_same_except_timing']+=len(orig)
            by=defaultdict(list)
            for r in read(p):
                by[r['env']].append(r)
            assert len(by)==dict(A4=8,H=9,B4=1,C=1,X=2,Y=2)[tag]
            pairs={(r['env'],r['new'],r['reference']):r for r in read(root/f'pairs_{s}.csv')}
            hrows=defaultdict(list)
            for r in read(root/f'hour_{s}.csv'):
                hrows[r['env'],r['method']].append(r)
            for env,rows in by.items():
                names=[r['method'] for r in rows]
                m=len(rows)
                assert m==dict(A4=4,H=13,B4=5,C=5,X=13,Y=13)[tag] and len(set(names))==m
                n=int(rows[0]['n'])
                f=rows[0]['hash']
                ref=np.fromfile(root/'private'/f'{env}_{s}.u16',dtype='<u2')
                hist=np.bincount(ref)
                assert len(ref)==n and len(hist)<=1<<m
                audit[tag+'_requests']+=n
                idx=np.arange(len(hist))
                bits=[(idx&(1<<i))!=0 for i in range(m)]
                streams.append(dict(tag=tag,seed=s,env=env,n=n,methods=m,hash=f))
                for i,r in enumerate(rows):
                    assert (int(r['seed']),int(r['n']),r['hash'])==(s,n,f)
                    assert int(hist[bits[i]].sum())==int(r['on_time'])
                    assert 0<=int(r['hits'])<=int(r['queries'])<=int(r['blocks'])
                    assert int(r['lookup_mc'])==25*int(r['queries'])
                    assert int(r['mc'])>=int(r['base_mc'])+int(r['extra_mc'])
                    assert int(r['accepted'])<=int(r['offers'])
                    if not names[i].startswith('async_') and tag in ('H','X','Y'):
                        hh=hrows.pop((env,names[i]))
                        assert len(hh)==24
                        for key in ('n','on_time','queries','hits','joins','copies','tx_kb'):
                            assert sum(int(x[key]) for x in hh)==int(r[key])
                    audit['checked_arms']+=1
                    for j in range(i):
                        rec=pairs.pop((env,names[i],names[j]))
                        wins=int(hist[bits[i]&~bits[j]].sum())
                        loss=int(hist[bits[j]&~bits[i]].sum())
                        assert [wins,loss,wins-loss]==[int(rec[k]) for k in ('rescued','harmed','net')]
                        audit['internal_mask_pairs']+=1
                if tag not in ('A4','B4','C'):
                    continue
                road=tag=='A4'
                root2=Path('runs',{'A4':'Zhu','B4':'He','C':'HeC'}[tag])
                fn=f'zhu_{s}.csv' if road else f'he_common_{s}.csv'
                rows2=read(root2/fn)
                for v in rows2:
                    if v.get('env',env)==env:
                        assert v['hash']==f and int(v['n'])==n
                b=next(x for x in rows2 if x.get('env',env)==env and x['method'] in ('core_s','prop'))
                mask=np.fromfile(root2/'private'/(f'{env}_{s}.u16' if road else f'prop_{s}.u8'),dtype='<u2' if road else 'u1')
                assert len(mask)==n and mask.max()<=1 and int(mask.sum())==int(b['on_time'])
                # Agreement and disagreement counts are computed in original input order.
                cross=np.bincount(ref.astype('int32')*2+mask,minlength=2*len(hist)).reshape(-1,2)
                assert np.array_equal(cross.sum(axis=1),hist)
                for i,k in enumerate(names):
                    w=int(cross[bits[i],0].sum())
                    l=int(cross[~bits[i],1].sum())
                    assert w-l==int(rows[i]['on_time'])-int(b['on_time'])
                    shared.append(dict(tag=tag,seed=s,env=env,new=k,reference=b['method'],n=n,
                                       rescued=w,harmed=l,net=w-l))
                audit['paper_streams']+=1
            assert not pairs and not hrows
    a=read(Path('runs/micro.csv'))
    assert len(a)==1000
    assert all(int(x['wait_on'])<=int(x['first_on'])<=int(x['group_on'])<=int(x['best_on']) for x in a)
    audit['static_candidates']=sum(int(x['plans']) for x in a)
    audit['micro_tasks']=sum(int(x['n']) for x in a)
    if initial:
        assert Path('runs/micro.csv').read_bytes()==(initial/'micro.csv').read_bytes()
    for what,rows in [('shared',shared),('streams',streams)]:
        with open('checks/'+what+'.csv','w',newline='') as out:
            writer=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    dates=[]
    for name in ('days','new'):
        for r in read(Path('data',name+'.csv')):
            dates.append(dict(seed=r['seed'],date=r['date'],workday=r['workday']))
    assert len({r['date'] for r in dates})==len(dates)==60
    with open('checks/dates.csv','w',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(dates[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(dates)
    audit['paper_mask_pairs']=len(shared)
    report=json.dumps(audit,indent=2,sort_keys=True)
    Path('checks/audit.json').write_text(report+'\n')
    print(report)


if __name__=='__main__':
    if not __debug__: raise RuntimeError("assertions required")
    main()
