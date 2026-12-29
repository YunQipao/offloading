#include "policy.hpp"
#include <random>
#include <iostream>
int main(){
 using namespace top9;
 std::mt19937 g(19);
 for(int z=0;z<300;z++){
    int n=3+g()%8;
    vector<Job> jobs;vector<Site> sites(n);
    for(auto&s:sites){s.rx=g()%780;s.tx=g()%480;s.cpu=g()%1400;}
    for(int j=0;j<int(z%11)+1;j++){
        Job x{int(g()%n),Time(50+g()%6800),{}};
        for(int b=0;b<6;b++){int k=3*b+g()%3;x.blocks.push_back({k,Time(300+k*19),k*15,k*14+50,unsigned(g()%3?0:1u<<(g()%n))});}
        jobs.push_back(x);
    }
    for(int gate=0;gate<=1;gate++){
        int d=0;
        for(const auto&m:{"direct","group","adaptive","port","edf","none","moore"}){
            auto x=choose(jobs,sites,1+z%8,10,m,gate);
            assert(x.actions.size()==6*(jobs.size()-x.rejected.size()));
            assert(x.trials<=10);
            if(std::string(m)=="direct")d=x.rejected.size();
            if(std::string(m)=="adaptive"||std::string(m)=="port"||std::string(m)=="group")assert(int(x.rejected.size())<=d);
            for(int i=0;i<int(x.actions.size());i++)if(x.actions[i].parent>=0){
                auto&p=x.actions[i];assert(p.parent<i);auto&o=x.actions[p.parent];
                assert(o.parent==-1&&!o.hit&&o.site==p.site);
                assert(jobs[o.job].blocks[o.block].key==jobs[p.job].blocks[p.block].key);
            }
        }
    }
 }
 std::cout<<"4200 interface checks passed\n";
}
