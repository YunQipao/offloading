"""Generate shared headers from the preserved v4-v6 implementations."""
from pathlib import Path
import sys,os,subprocess
ROOT=Path(__file__).resolve().parents[1]
V6=ROOT.parent/'v6'
sys.path.insert(0,str(V6/'src'))
import build6
from build6 import swap
INC=ROOT/'bin/include'
def headers():
    build6.inc=INC
    build6.build_headers()
    d=INC/'demand.hpp'
    d.write_text(swap(d.read_text(),'explicit BEnv(int s','BEnv()=default;\n    explicit BEnv(int s'))
    (INC/'he_small.hpp').write_text(swap((INC/'he.hpp').read_text(),'K=50,T=60','K=50,T=12'))
    (INC/'zhu.hpp').write_text((ROOT.parent/'src/zhu.hpp').read_text())
def compile_program(program):
    sub='tests' if program.endswith('_test') else 'src'
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc','-I../v5/src','-I../v6/src',sub+'/'+program+'.cpp','-o','bin/'+program],check=True)
if __name__=='__main__':
    headers()
    for program in sys.argv[1:]:compile_program(program)
