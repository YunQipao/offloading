from pathlib import Path
from prune import accelerate
import subprocess
p=Path('bin/test')
p.mkdir(exist_ok=True,parents=True)
h=accelerate(Path('../v9/src/policy.hpp').read_text())
(p/'policy.hpp').write_text(h)
(p/'check.cpp').write_text(r'''
#include "policy.hpp"
#include <random>
#include <iostream>
using namespace top9;
int main(){
 std::mt19937 g(777);
 for(int t=0;t<5000;t++){
    Config c;c.n=2+g()%9;c.prop=g()%200;c.mbps=1+g()%150;
    State s(c.n);for(auto& r:s.res)r.add(g()%4000,1+g()%5000);
    vector<Job> jobs;
    for(int i=0;i<8;i++){
        Job j{int(g()%c.n),Time(500+g()%25000),{}};
        for(int b=0;b<4;b++){
            int k=b*5+g()%5;
            j.blocks.push_back({k,200+40*k,k*100,500+20*k,(g()%4==0?1u<<(g()%c.n):0u)});
        }
        jobs.push_back(j);
    }
    auto x=Planner(jobs,c,s,0,true,"direct").solve(),y=Planner(jobs,c,s,0,true,"bound").solve();
    assert(x.rejected==y.rejected&&x.finish==y.finish&&x.actions.size()==y.actions.size());
    for(size_t i=0;i<x.actions.size();i++){
        auto a=x.actions[i],b=y.actions[i];
        assert(a.job==b.job&&a.block==b.block&&a.site==b.site&&a.hit==b.hit&&a.copy==b.copy&&a.parent==b.parent&&a.upload==b.upload&&a.download==b.download&&a.start==b.start);
    }
 }
 std::cout<<"5000 matched decisions\n";
}''')
subprocess.run('g++ -O3 -std=c++17 -I../v9/src bin/test/check.cpp -o bin/test/check'.split(),check=True)
subprocess.run(['bin/test/check'],check=True)
