"""Paired overload panel. Each child replays six arms of a fixed input."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,time,os,signal,gzip
base=Path('tmp')
base.mkdir(exist_ok=True)
def timing():
    return Path('../runs/time').exists() and not Path('../results/time_audit.json').exists()
def wait():
    while timing():time.sleep(1)
wait()
subprocess.run(['python3','-B','build.py'],check=True)
subprocess.run(['tmp/stress'],check=True)
out=Path('results')
out.mkdir(exist_ok=True)
(out/'source.sha256').write_bytes((base/'source.sha256').read_bytes())
def ticket(x):
    wait()
    path=base/('%d_%d_%d.csv'%x)
    with path.open('wb') as f,subprocess.Popen(['tmp/stress',*map(str,x),'100'],stdout=f) as p:
        while p.poll() is None:
            if timing():
                p.send_signal(signal.SIGSTOP)
                wait()
                p.send_signal(signal.SIGCONT)
            try:p.wait(.2)
            except subprocess.TimeoutExpired:continue
        assert p.returncode==0
    data=path.read_bytes()
    assert data.count(b'\n')==60
    return data
grid=[(seed,bw,load) for seed in range(31500,31516) for load in [100,175,250,350] for bw in [10,25]]
names='seed mbps load cpu_pct trace arm gate station n flagged ontime byend cpu_us fg_us bg_us core_first core_last core_peak core_tail nic_first nic_last nic_peak nic_tail queries_all query_loss_all extra_mc admitted_mc fg_kb'
start=time.time()
with ThreadPoolExecutor(max_workers=2) as pool, gzip.GzipFile(str(out/'sites.csv.gz'),'wb',mtime=0) as f:
    f.write((','.join(names.split())+'\n').encode())
    for i,row in enumerate(pool.map(ticket,grid),1):
        f.write(row)
        if i%8==0:print(i,len(grid),round(time.time()-start,2),flush=True)
