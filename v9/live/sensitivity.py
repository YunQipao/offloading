"""Fixed-deadline sensitivity. Only the controller's compression estimate changes."""
from pathlib import Path
import argparse,subprocess,sys,shutil
P=argparse.ArgumentParser()
P.add_argument('task',choices=['prepare','run','verify'])
P.add_argument('dest',type=Path,nargs='?',default=Path('sensitivity'))
P.add_argument('--header',type=Path,default=Path('../bin/second/policy.hpp'))
args=P.parse_args()
D=Path('tmp/estimate')
D.mkdir(parents=True,exist_ok=True)
def swap(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def prepare():
    if args.header.resolve()!=(D/'policy.hpp').resolve():
        shutil.copyfile(args.header,D/'policy.hpp')
    m=Path('machine.hpp').read_text()
    m=swap(m,'struct Machine{','''struct Machine{
    bool scaled=false;
    T estimate(int k)const{return scaled?(cost[k]*17+5)/10:cost[k];}''')
    m=swap(m,'o.kind==PACK?cost[o.k]:lookup[o.k]','o.kind==PACK?estimate(o.k):lookup[o.k]')
    (D/'machine.hpp').write_text(m)
    s=Path('stream.cpp').read_text()
    s=swap(s,'{{20000,32},{20000,120},{30000,32},{30000,120}}','{{20000,32},{20000,120}}')
    s=swap(s,'{"direct","none","port","group","adaptive"}','{"direct","quick","adaptive","direct_x17","quick_x17","adaptive_x17"}')
    s=swap(s,'for(bool g:{false,true})','for(bool g:{true})')
    s=swap(s,'RNG order(582902);','RNG order(415019);')
    s=swap(s,'horizon(T(step)*f.size()){}','''horizon(T(step)*f.size()){
            scaled=(arm.find("_x17")!=string::npos);
            // The shared arrival trace and absolute deadlines are already frozen.
            for(size_t i=0;i<f.size();i++)for(int j=0;j<J;j++){
                auto& q=f[i].jobs[j];auto& original=basis[i].jobs[j];
                for(auto& x:q.blocks){assert(x.cpu==cost[x.key]);x.cpu=estimate(x.key);}
                assert(q.due==original.due&&f[i].at==basis[i].at);
            }
        }''')
    s=swap(s,'top9::choose(b.jobs,sites,rate,t,arm,gate)','top9::choose(b.jobs,sites,rate,t,arm.substr(0,arm.find(\'_\')),gate)')
    s=swap(s,'reject,on_time";','reject,on_time,estimate_sum_us,due_sum_us";')
    s=swap(s,'for(auto t:b.done)batch<<','''T nominal=0,due=0;
            for(auto&x:b.jobs){
                due+=x.due;
                for(auto&block:x.blocks)nominal+=block.cpu;
            }
            batch<<','<<nominal<<','<<due;
            for(auto t:b.done)batch<<''')
    (D/'estimate.cpp').write_text(s)
    shell=Path('run.sh').read_text()
    shell=swap(shell,'cd "$(dirname "$0")"','cd "$(dirname "$0")/../.."')
    shell=swap(shell,'-I../src stream.cpp -o tmp/stream','-I../src -I. tmp/estimate/estimate.cpp -o tmp/estimate/estimate')
    shell=swap(shell,'tmp/stream tmp/corpus','tmp/estimate/estimate tmp/corpus')
    shell=swap(shell,'../src/{api,policy}.hpp run.sh',
        '../src/{api,policy}.hpp run.sh ../src/{build,second}.py analyze.py verify.py sensitivity.py tmp/estimate/{estimate.cpp,machine.hpp,policy.hpp,run.sh}')
    (D/'run.sh').write_text(shell)
prepare()
if args.task=='run':
    subprocess.run(['bash',str(D/'run.sh'),str(args.dest),'31101','20','20'],check=True)
if args.task=='verify':
    subprocess.run([sys.executable,'-B','sensitivity_stats.py','verify',str(args.dest)],check=True)
