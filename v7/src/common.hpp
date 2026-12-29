#pragma once
#include "kernel.hpp"
#include <queue>
#include <climits>
#include <functional>

using Jobs=vector<Job>;
constexpr i64 SPAN=24*SECOND, WARM=2*SPAN, END=26*SPAN;
inline i64 TTL=SPAN;
constexpr int CAPACITY=3600, QUANTUM=32;
struct Metrics{
    i64 queries=0,hits=0,joins=0,pre_mc=0,base_mc=0,extra_mc=0,writes_kb=0,
        he_am=0,he_steps=0,he_moves=0,he_unstable=0,pre_count=0,dp_calls=0,
        dp_scaled=0,offsite=0,peak_kb=0,fg_kb=0,bg_kb=0,fg_us=0,bg_us=0,
        peak_us=0,direct_us=0;
};
struct Common{
    const Net& net;
    int seed,cap;
    Metrics stats;
    array<i64,10> cpu{},lane{},head{},end_bg{},work_us{};
    i64 total_mc=0,now=0;
    vector<i64> finish_us;
    struct Request{int key,kb,left; i64 at;};
    array<deque<Request>,10> pending;
    array<deque<tuple<i64,int,int>>,10> installing;
    array<map<int,i64>,10> cache;
    array<map<int,int>,10> sizes;
    array<int,10> used{};
    int paid[26][10]{};
    Common(const Net& n,int s,int c):net(n),seed(s),cap(c){
        assert(n.shared&&n.nodes==10&&cap>=0);
    }
    void record(const Job& j,i64 finish){
        assert(finish>=j.at);
        if(j.at>=WARM)finish_us.push_back(finish);
    }
    i64 compute(int v,i64 t,int mc){
        assert(v>=0&&v<10&&mc>0);
        total_mc+=mc;
        return cpu[v]=max(cpu[v],t)+net.cpu(mc,v);
    }
    i64 send(int v,int dst,i64 ready,int kb){
        assert(dst>=0&&dst<10&&kb>0&&v>=0&&v<10);
        if(v==dst)return ready;
        i64 prior=lane[dst],dt=net.wire(kb);
        i64 direct=prior==end_bg[dst]?max(0LL,prior-max(ready,head[dst])):0;
        assert(direct<=net.wire(QUANTUM));
        stats.direct_us+=direct;
        stats.peak_us=max(stats.peak_us,direct);
        stats.fg_kb+=kb;
        stats.fg_us+=dt;work_us[dst]+=dt;
        lane[dst]=max(ready,prior)+dt;
        assert(lane[dst]>=work_us[dst]);
        return lane[dst]+net.prop[dst];
    }
    int frame(i64 t)const{assert(t>=0);return int(min(25LL,t/SPAN));}
    int remaining(int v,i64 t)const{return cap?cap-paid[frame(t)][v]:INT_MAX;}
    bool charge(int v,int kb,i64 t){
        assert(kb>0&&v>=0&&v<10);
        if(kb>remaining(v,t))return false;
        paid[frame(t)][v]+=kb;stats.writes_kb+=kb;
        return true;
    }
    bool has(int v,int k)const{return cache[v].count(k);}
    bool busy(int v)const{return !pending[v].empty()||!installing[v].empty();}
    void drop(int v,int k){
        assert(has(v,k));
        used[v]-=sizes[v].at(k);sizes[v].erase(k);cache[v].erase(k);
        assert(used[v]>=0);
    }
    bool fetch(int v,int key,int kb,i64 t){
        assert(t==now&&kb>0);
        if(sizes[v].count(key)||kb+used[v]>CAPACITY||!charge(v,kb,t))return false;
        sizes[v][key]=kb;used[v]+=kb;
        stats.peak_kb=max(stats.peak_kb,i64(used[v]));
        pending[v].push_back({key,kb,kb,t});
        return true;
    }
    void advance(i64 t){
        assert(t>=now);now=t;
        for(int v=0;v<10;v++){
            auto &q=pending[v];auto &z=installing[v];
            while(!q.empty()){
                auto&a=q.front();
                i64 start=max(a.at,lane[v]);if(start>=t)break;
                int part=min(a.left,QUANTUM);i64 dt=net.wire(part);
                head[v]=start;end_bg[v]=lane[v]=start+dt;
                stats.bg_kb+=part;stats.bg_us+=dt;work_us[v]+=dt;
                assert(lane[v]>=work_us[v]);
                a.left-=part;
                if(!a.left){z.emplace_back(lane[v]+net.prop[v],a.key,a.kb);q.pop_front();}
            }
            while(!z.empty()&&get<0>(z.front())<=t){
                auto [at,k,b]=z.front();z.pop_front();
                assert(!has(v,k)&&sizes[v].at(k)==b);
                cache[v][k]=at+TTL;
            }
            auto &c=cache[v];
            for(auto it=c.begin();it!=c.end();){
                int k=it->first;bool expired=it->second<=t;++it;
                if(expired)drop(v,k);
            }
        }
    }
};
