"""Fresh paired TOP2 long streams. No tuning, selection or training here."""
from pathlib import Path
import os, sys, json, hashlib, shutil, struct, itertools, subprocess, csv, time
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict

D=Path('runs/panel')
R=Path('results')
M=Path('models')
V=Path('../../v8')
PANEL=list(itertools.product(range(71100,71120),['stream','burst'],[10,100]))
KEEP='seed env hash n on_time mean_ms p95_ms p99_ms blocks requests ind_mc base_mc extra_mc queries fg_kb bg_kb offsite flag_check tail_growth_ms drain_ms'.split()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def init():
    D.mkdir(parents=True,exist_ok=True)
    shutil.copy2(V/'bin/bench8',D/'bench8')
    actors={'v8':V/'src/dgma/actor.bin','zero':D/'zero.bin','initial':M/'initial.bin','v9':M/'actor.bin'}
    n=actors['v8'].stat().st_size
    actors['zero'].write_bytes(b'DGMAv801'+bytes(n-8))
    return actors


def trial(ticket):
    (seed,load,bw),(name,path)=ticket
    home=D/name/f'{load}_{bw}_{seed}'
    home.mkdir(parents=True,exist_ok=True)
    methods=['dgma','dgplus']+(['greedy','eco','local'] if name=='zero' else [])
    line=[D/'bench8',home,str(seed),load,str(bw),'3600','24','100','-1','100','0','5','0','0',*methods]
    def stamp():
        return digest(path)+' '+digest(D/'bench8')
    marker=home/'ok'
    env=f'{load}_{bw}_3600'
    if not (marker.is_file() and marker.read_text()==stamp()):
        while Path("runs/pause").exists():time.sleep(1)
        subprocess.run(line,env=dict(os.environ,DGMA_WEIGHTS=str(path)),check=True)
    with (home/f'scores_{env}_{seed}.csv').open() as f:
        data=list(csv.DictReader(f))
    flags=(home/f'private/{env}_{seed}.u32').read_bytes()
    flags=struct.unpack('<'+'I'*int(data[0]['n']),flags)
    assert [a['method'] for a in data]==methods and max(flags)<2**len(methods)
    rows=[]
    for i,a in enumerate(data):
        assert sum((v>>i)&1 for v in flags)==int(a['on_time'])
        method=a['method']
        if method.startswith('dg'):
            label=name+'_'+('raw' if method=='dgma' else 'plus')
            assert int(a['base_mc'])==int(a['ind_mc'])
            assert int(a['extra_mc'])==int(a['queries'])==0
        else:label=method
        rows.append(dict(policy=label,load=load,bw=bw,**{k:a[k] for k in KEEP}))
    marker.write_text(stamp())
    return rows


def main():
    actors=init()
    warm='--warm' in sys.argv
    if warm:del actors['v9'],actors['initial']
    else:
        chosen=json.loads((R/'selected.json').read_text())
        assert digest(actors['v8'])==chosen['old_sha256']
        for k in ['initial','v9']:assert digest(actors[k])==chosen['sha256'][actors[k].name]
    jobs=list(itertools.product(PANEL,actors.items()))
    rows=[]
    with ThreadPoolExecutor(max_workers=int(os.getenv('JOBS','2'))) as p:
        for i,q in enumerate(p.map(trial,jobs),1):
            rows.extend(q)
            if i%20==0:print(i,len(jobs),time.ctime(),flush=True)
    if warm:return
    groups=defaultdict(list)
    for q in rows:groups[q['seed'],q['env']].append(q)
    assert len(groups)==len(PANEL)
    for k,g in groups.items():
        assert len(g)==len({a['policy'] for a in g})==11
        for field in 'hash n requests ind_mc'.split():assert len({a[field] for a in g})==1
    with (R/'panel.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
    audit=dict(conditions=len(groups),rows=len(rows),hashes_checked=len(rows),flag_checks=len(rows),
         policy_hashes={k:digest(v) for k,v in actors.items()},bench8=digest(D/'bench8'))
    (R/'panel_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(audit,flush=True)


if __name__=='__main__':main()
