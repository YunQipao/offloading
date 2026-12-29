"""Cross-check unfiltered replays against the existing non-instrumented binary."""
import subprocess,csv,json
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
from collections import defaultdict
def run():
    exe=Path('../bin/bench8')
    cases=[(31500,10,100),(31501,25,175),(31502,10,250),(31503,25,350)]
    data=defaultdict(list)
    with gzip.open('results/sites.csv.gz','rt') as f:
        for d in csv.DictReader(f):
            if d['gate']=='0':
                data[(int(d['seed']),int(d['mbps']),int(d['load']),d['arm'])].append(d)
    assert subprocess.check_output(['tmp/stress']).strip()==b'PASS'
    passed=0
    with TemporaryDirectory(dir='tmp') as root:
        for seed,mbps,load in cases:
            subprocess.run(list(map(str,[exe,root,seed,'stream',mbps,3600,24,100,-1,load,0,5,0,0,'eco','greedy','none'])),check=True)
            with open(f'{root}/scores_stream_{mbps}_3600_{seed}.csv') as f:
                for z in csv.DictReader(f):
                    sample=data[(seed,mbps,load,z['method'])]
                    assert len(sample)==10
                    for k,dst in [('n','n'),('on_time','ontime')]:
                        assert int(z[k])==sum(int(q[dst]) for q in sample)
                    for k,dst in [('hash','trace'),('queries','queries_all'),('extra_mc','extra_mc'),('fg_kb','fg_kb'),('ind_mc','admitted_mc')]:
                        assert all(z[k]==q[dst] for q in sample)
                    passed+=1
    assert passed==12
    info=dict(replays=passed,cases=cases,partition_tests=3000,deadline_tie='pass',queued_and_paid='pass',window_clip='pass')
    Path('results/regression.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info)
if __name__=='__main__':run()
