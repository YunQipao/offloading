"""Build v6 without mutating either previous version."""
import importlib.util
from pathlib import Path
import os,subprocess,sys
from protect import patch

HERE=Path(__file__).resolve().parents[1]
V5=HERE.parent/'v5'
spec=importlib.util.spec_from_file_location('prior',V5/'src/build.py')
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
swap=prior.replace
inc=HERE/'bin/include'

def build_headers():
    prior.INCLUDE=inc
    prior.headers()
    def write(name,value): (inc/name).write_text(value)
    def read(name):return (inc/name).read_text()
    k=swap(read('kernel.hpp'),'bool B=false;', 'bool B=false, shared=false;')
    assert k.count('s.wire[v][d]')==3
    k=k.replace('s.wire[v][d]','s.wire[net.shared?d:v][d]')
    k=swap(k,'array<i64,M> cpu{};','array<i64,M> cpu{},bg_start{},bg_end{},busy_us{}; i64 direct_hold=0,peak_block=0,all_tx=0;')
    k=swap(k,'s.wire[net.shared?d:v][d]=b;c.tx+=kb;', """if(net.shared){
            i64 prior=s.wire[d][d];
            assert(start>=prior && b>start && prior>=s.bg_end[d]);
            i64 wait=prior==s.bg_end[d]?max(0LL,prior-max(t,s.bg_start[d])):0;
            s.direct_hold+=wait;
            s.peak_block=max(s.peak_block,wait);
            s.busy_us[d]+=b-start;
            s.all_tx+=kb;
        }
        s.wire[net.shared?d:v][d]=b;c.tx+=kb;""")
    write('kernel.hpp',k)
    ctl,group=patch(read('controller.hpp'),read('group.inc'))
    write('controller.hpp',ctl);write('group.inc',group)
    # Shared-ingress runs charge one aggregate link per destination.
    risk=(HERE/'src/protect.hpp').read_text()
    risk=swap(risk,'if(u!=v){','if(net.shared?u==v:u!=v){')
    risk=swap(risk,'int links=max(1,net.nodes-1);','int links=net.shared?1:max(1,net.nodes-1);')
    write('protect.hpp',risk)
    g=(V5/'src/guard.cpp').read_text()
    g=g[:g.index('int main(')]
    g=swap(g,'{"cpu",0,2,true,true,true,3}', '''{"cpu",0,2,true,true,true,3},
        {"post",0,2,true,true,true,4}, {"search",0,4,false}, {"v6",0,4,true,true,true,4}''')
    g=swap(g,'(name=="open"||name=="old")','(name=="open"||name=="old"||name=="search")')
    g=swap(g,'bool external=false','int bw, bool external=false')
    g=swap(g,'n.mbps=10;\n    for(int v=', 'n.mbps=bw;\n    for(int v=')
    g=swap(g,'Replay run(seed,dir,env,n,arms());','Replay run(seed,dir,env+"_"+to_string(bw),n,arms());')
    write('guard6.inc',g)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    build_headers()
    for name in sys.argv[1:]:
        where='tests' if name.endswith('_test') else 'src'
        subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc','-I../v5/src',
                        f'{where}/{name}.cpp','-o',f'bin/{name}'],cwd=HERE,check=True)
