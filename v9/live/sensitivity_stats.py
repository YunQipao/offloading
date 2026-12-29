"""Apply the shared audit and test every batch's estimates and absolute deadlines."""
from pathlib import Path
import argparse,subprocess,sys
P=argparse.ArgumentParser()
P.add_argument('task',choices=['analyze','verify','prepare'])
P.add_argument('dest',nargs='?',default='sensitivity')
args=P.parse_args()
D=Path('tmp/estimate')
D.mkdir(parents=True,exist_ok=True)
def swap(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
s=Path('analyze.py').read_text()
s=swap(s,'default=30781','default=31101')
s=swap(s,'steps=[20000,30000]','steps=[20000]')
s=swap(s,"arms=['adaptive','direct','group','none','port']",
       "base_arms=['direct','quick','adaptive']\narms=base_arms+[x+'_x17' for x in base_arms]")
s=swap(s,'gate=[0,1]','gate=[1]')
s=swap(s,'nunique().eq(10).all() and a.order.between(0,9)','nunique().eq(6).all() and a.order.between(0,5)')
s=swap(s,'scenarios=4','scenarios=2')
s=swap(s,'done=b[[',"""# Verify all nominal inputs and the actual per-batch charged prediction.
assert np.array_equal(b.due_sum_us.to_numpy(),due.sum(1))
assert b.groupby(key).due_sum_us.nunique().eq(1).all()
def projected(mult):
    duration=((c.cpu_us.to_numpy()[values]*mult+5)//10).sum(1)
    sums=r.assign(projected=duration).groupby(key).projected.sum()
    return sums.reindex(pd.MultiIndex.from_frame(b[key])).to_numpy()
original=projected(10)
scaled=projected(17)
assert (scaled>original).all()
assert np.array_equal(b.estimate_sum_us.to_numpy(),np.where(b.arm.str.endswith('_x17'),scaled,original))
done=b[[""")
start=s.index("    for label,p in w.groupby('arm'):")
end=s.index("save(pd.DataFrame(rows),'paired')",start)
s=s[:start]+"""    for arm in base_arms:
        pair(step,rate,w[w.arm==arm+'_x17'],w[w.arm==arm],arm+'_x17_minus_original')
    for suffix in ['', '_x17']:
        for arm in ['adaptive','quick']:
            pair(step,rate,w[w.arm==arm+suffix],w[w.arm=='direct'+suffix],arm+suffix+'_minus_direct'+suffix)
"""+s[end:]
s=swap(s,'summary=dict(seeds=',"""summary=dict(estimate_and_deadline_checks=len(b),nominal_x10=[10,17],
    analysis_sha256={f:digest(Path(f)) for f in ['sensitivity_stats.py','intervals.py']},seeds=""")
(D/'analyze_sensitivity.py').write_text(s)
v=swap(Path('verify.py').read_text(),"'analyze.py'","'tmp/estimate/analyze_sensitivity.py'")
(D/'verify_sensitivity.py').write_text(v)
def run(*cmd):
    subprocess.run([sys.executable,'-B',*cmd],check=True)
if args.task=='analyze':
    run(str(D/'analyze_sensitivity.py'),args.dest)
    run('intervals.py',args.dest)
if args.task in ('analyze','verify'):
    run(str(D/'verify_sensitivity.py'),args.dest)
    run('intervals.py',args.dest,'--check')
