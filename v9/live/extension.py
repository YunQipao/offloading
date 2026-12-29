"""A separate, held-out four-arm replay, preserving the first live benchmark."""
from pathlib import Path
import argparse,subprocess,sys,shutil
P=argparse.ArgumentParser()
P.add_argument('task',choices=['prepare','analyze','verify','run'])
P.add_argument('dest',type=Path,nargs='?',default=Path('extension'))
P.add_argument('--header',type=Path,default=Path('../bin/second/policy.hpp'))
args=P.parse_args()
D=Path('tmp/extension')
D.mkdir(parents=True,exist_ok=True)
def swap(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new)
def prepare():
    # Only change grid, order seed and the local include path. Everything
    # else (including the clock, worker IPC and scoring) is shared.
    policy=args.header
    assert policy.exists(), 'Build v9/bin/second/policy.hpp first (see README).'
    if policy.resolve()!=(D/'policy.hpp').resolve():shutil.copyfile(policy,D/'policy.hpp')
    src=Path('stream.cpp').read_text()
    src=swap(src,'{{20000,32},{20000,120},{30000,32},{30000,120}}','{{20000,32},{20000,120}}')
    src=swap(src,'{"direct","none","port","group","adaptive"}','{"direct","quick","adaptive","pair"}')
    src=swap(src,'for(bool g:{false,true})','for(bool g:{true})')
    src=swap(src,'RNG order(582902);','RNG order(581701);')
    (D/'second.cpp').write_text(src)
    code=Path('analyze.py').read_text()
    code=swap(code,'default=30781','default=30901')
    code=swap(code,'steps=[20000,30000]','steps=[20000]')
    code=swap(code,"arms=['adaptive','direct','group','none','port']","arms=['pair','quick','direct','adaptive']")
    code=swap(code,'gate=[0,1]','gate=[1]')
    code=swap(code,'nunique().eq(10).all() and a.order.between(0,9)','nunique().eq(4).all() and a.order.between(0,3)')
    code=swap(code,'scenarios=4','scenarios=2')
    start=code.index("    for label,p in w.groupby('arm'):")
    end=code.index("save(pd.DataFrame(rows),'paired')",start)
    code=code[:start]+"""    for label in ['direct','quick','adaptive']:
        pair(step,rate,w[w.arm=='pair'],w[w.arm==label],'pair_minus_'+label)
    pair(step,rate,w[w.arm=='quick'],w[w.arm=='direct'],'quick_minus_direct')
"""+code[end:]
    (D/'analyze_extension.py').write_text(code)
    v=Path('verify.py').read_text()
    v=swap(v,"'analyze.py'","'tmp/extension/analyze_extension.py'")
    (D/'verify_extension.py').write_text(v)
    script=Path('run.sh').read_text()
    script=swap(script,'${2:-30750}','${2:-30901}')
    script=swap(script,'${3:-1}','${3:-20}')
    script=swap(script,'cd "$(dirname "$0")"','cd "$(dirname "$0")/../.."')
    script=swap(script,'-I../src stream.cpp -o tmp/stream','-I../src -I. tmp/extension/second.cpp -o tmp/extension/second')
    script=swap(script,'tmp/stream tmp/corpus','tmp/extension/second tmp/corpus')
    script=swap(script,'../src/{api,policy}.hpp run.sh',
        '../src/{api,policy}.hpp run.sh ../src/{build,second}.py analyze.py verify.py extension.py tmp/extension/{second.cpp,policy.hpp,run.sh,analyze_extension.py,verify_extension.py}')
    (D/'run.sh').write_text(script)
def invoke(name):
    subprocess.run([sys.executable,'-B',str(D/name),str(args.dest)],check=True)
prepare()
if args.task=='run':
    subprocess.run(['bash',str(D/'run.sh'),str(args.dest),'30901','20','20'],check=True)
if args.task in ('run','analyze'):invoke('analyze_extension.py')
if args.task in ('run','verify'):invoke('verify_extension.py')
