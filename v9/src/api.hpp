#pragma once
#include <vector>
#include <string>
namespace top9 {
using Time=long long;
struct Block{int key;Time cpu;int in_bytes,out_bytes;unsigned mask;};
struct Job{int dst;Time due;std::vector<Block> blocks;};
struct Site{Time cpu,rx,tx;};
struct Action{int job,block,site;bool hit,copy;int parent;Time upload=0,start=0,download=0;};
struct Decision{std::vector<Action> actions;std::vector<int> rejected;int trials=0;};
inline Decision choose(const std::vector<Job>& jobs,const std::vector<Site>& sites,int mbps,Time now,std::string mode,bool gate);
}
