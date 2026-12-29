"""Build v5 in isolation, keeping the published v4 source and result hashes intact."""
import argparse
import os
from pathlib import Path
import subprocess
import shutil

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'bin'
INCLUDE=BIN/'include'

def replace(code,old,new):
    if code.count(old)!=1: raise ValueError(old)
    return code.replace(old,new)

def headers():
    INCLUDE.mkdir(parents=True,exist_ok=True)
    for name in ['group.inc','kernel.hpp','demand.hpp','he.hpp','flow.hpp','controller.hpp']:
        s=(ROOT.parent/'src'/name).read_text()
        if name=='controller.hpp':
            s=replace(s,'#include "kernel.hpp"','#include "kernel.hpp"\n#include "guard.hpp"')
            s=replace(s,'bool protect,merge=true,menu=true;', 'bool protect,merge=true,menu=true; int guard=0;')
            s=replace(s,'if(config.protect){', '''if(config.guard){
         assert(config.protect);
         commit=risk_allow(config.guard,st,keep,net,demand,release,cadence,candidate.score.on-best.score.on);
       } else if(config.protect){''')
        if name=='flow.hpp':
            s=replace(s,'     for(int i=0;i<e.job.n;i++){','''     const bool bounded=w.config.query==4;
     const bool free=!bounded||w.st.cpu[d]<=now;
     for(int i=0;i<e.job.n;i++){''')
            s=replace(s,'if(!enabled||!w.check','''bool fits=!bounded || (max(now,w.st.cpu[d])+net.cpu(25,d)<=now+gap/5);
       if(!free||!fits||!enabled||!w.check''')
            s=replace(s,'     pending.push(e);','''     if(bounded)assert(e.ready<=now+gap/5);
     pending.push(e);''')
        (INCLUDE/name).write_text(s)

def build(name):
    loc='tests' if name.endswith('_test') else 'src'
    command=[os.environ.get('CXX','g++'),'-std=c++17','-O3','-Ibin/include','-Isrc',f'{loc}/{name}.cpp','-o',f'bin/{name}']
    subprocess.run(command,cwd=ROOT,check=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('program',nargs='*')
    headers()
    for prog in parser.parse_args().program: build(prog)
