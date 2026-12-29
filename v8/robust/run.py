"""From v8/robust after ../results/main.csv.gz. Limit simulation to two jobs."""
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
from itertools import product
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import time

METHODS = 'eco pace greedy none edf'.split()
SCENARIOS = {'reference':(0,0),'upload':(50,0),'sender':(0,1),'both':(50,1),'large':(200,1)}
CASES = list(product(range(12100,12130), ('stream','burst','batch'), (10,100), SCENARIOS))
KEEP = ('seed env method hash n on_time mean_ms p95_ms p99_ms requests blocks ind_mc '
        'base_mc extra_mc queries hits joins fg_kb bg_kb fg_us bg_us writes_kb peak_kb '
        'peak_us direct_us tests extra_trials offers accepted tail_growth_ms drain_ms '
        'flag_check input_kb copy_input_kb sender_delay_us').split()


def run(case):
    seed,load,rate,scenario = case
    size,sender = SCENARIOS[scenario]
    env = f'{load}_{rate}_3600'
    d = Path('build')/scenario/f'{env}_{seed}'
    while Path('../runs/time').is_dir() and not Path('../results/time_audit.json').exists():
        time.sleep(1)
    subprocess.run(['build/panel', d,str(seed),load,str(rate),'3600','24','100','-1',
                    '100','0','5','0','0']+METHODS,
                   env=dict(os.environ, INPUT_KB=str(size),SEND_LIMIT=str(sender)),check=True)
    with (d/f'scores_{env}_{seed}.csv').open() as f:
        rows = list(csv.DictReader(f))
    assert [r['method'] for r in rows]==METHODS
    mask = (d/f'private/{env}_{seed}.u32').read_bytes()
    flags = struct.unpack('<'+'I'*int(rows[0]['n']),mask)
    assert max(flags)<2**len(METHODS)
    for i,r in enumerate(rows):
        assert sum((m>>i)&1 for m in flags)==int(r['on_time'])
        assert int(r['queries'])*25==int(r['lookup_mc'])
        assert int(r['extra_mc'])*5<=int(r['ind_mc'])
        assert int(r['extra_mc'])+int(r['base_mc'])<=int(r['ind_mc'])
        assert int(r['copy_input_kb'])<=int(r['input_kb'])<=int(r['fg_kb'])
        assert size or int(r['input_kb'])==0
        assert sender or int(r['sender_delay_us'])==0
    return [dict(scenario=scenario,load=load,bw=rate,upload_kb=size,sender=sender,
                 **{k:r[k] for k in KEEP}) for r in rows]


def audit(rows):
    with gzip.open('../results/main.csv.gz','rt') as f:
        ref={(r['seed'],r['env'],r['method']):r for r in csv.DictReader(f)}
    matched = 0
    assert len(rows)==len(CASES)*len(METHODS)
    for r in rows:
        x = ref[str(r['seed']),r['env'],r['method']]
        for k in 'seed env method hash n requests blocks ind_mc'.split():
            assert str(r[k])==x[k],(k,r[k],x[k])
        if r['scenario']=='reference':
            for k in 'on_time flag_check base_mc extra_mc queries hits joins fg_kb bg_kb writes_kb peak_kb direct_us tests offers accepted'.split():
                assert str(r[k])==x[k],(k,r[k],x[k])
            matched+=1
    assert matched==len(CASES)//len(SCENARIOS)*len(METHODS)
    return {'flows':len(CASES)//len(SCENARIOS),'rows':len(rows),
            'matched_reference_rows':matched,'matched_hashes':len(rows),
            'settings':SCENARIOS,'methods':METHODS,
            'seeds_inclusive':[12100,12129],'flag_checks':len(rows)}


if __name__=='__main__':
    out=Path('results')
    out.mkdir(exist_ok=True)
    rows=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i,rr in enumerate(pool.map(run,CASES),1):
            rows.extend(rr)
            if i%50==0:print(i,len(CASES),time.ctime(),flush=True)
    stats=audit(rows)
    print(stats,flush=True)
    with gzip.open(out/'matched.csv.gz','wt') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (out/'audit.json').write_text(json.dumps(stats,indent=2)+'\n')
    shutil.copyfile('build/sources.sha256',out/'sources.sha256')
