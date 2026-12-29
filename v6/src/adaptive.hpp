#pragma once
#include <algorithm>
#include <cassert>
#include <cmath>
#include <list>
#include <string>
#include <vector>
#include <unordered_map>

// All sizes in capacity units. Counts describe only completed inputs.
// Slow transfers are proposals: a caller may install them only after delivery.
struct Dual {
    struct Stat { int bytes=0,count=0,seen=0,in_frame=0,last=-1;
        double freq=0; int last_freq=-1; };
    using List=std::list<int>;
    struct Resident { bool protected_now; List::iterator pos; };
    int capacity,used=0,locked=0;
    std::string mode;
    long long fast_writes=0,slow_writes=0,total_written=0,frames=0,peak=0;
    long long repeat=0,within=0,all=0,protected_sum=0,proposal_units=0;
    double short_share=.5;
    std::unordered_map<int,Stat> past;
    std::unordered_map<int,Resident> resident;
    List probation,stable;
    std::vector<int> active;
    Dual(int cap,std::string name):capacity(cap),mode(name){
        assert(cap>0 && (mode=="dual"||mode=="fixed"||mode=="fast"||mode=="lru"||mode=="slow"||mode=="off"||mode=="rank"));
    }
    bool has(int k) const {return resident.find(k)!=resident.end();}
    void touch(int k){
        auto i=resident.find(k);
        if(i==resident.end())return;
        auto &q=i->second.protected_now?stable:probation;
        q.splice(q.begin(),q,i->second.pos);
    }
    void pin(int k,bool on){
        auto a=resident.find(k);
        assert(a!=resident.end());auto &x=a->second;
        if(x.protected_now==on)return;
        locked+=(on?1:-1)*past.at(k).bytes;
        auto &q=on?stable:probation;
        auto &other=on?probation:stable;
        q.splice(q.begin(),other,x.pos);
        x.protected_now=on;
    }
    void evict(int k){
        auto x=resident.at(k);
        auto size=past.at(k).bytes;
        if(x.protected_now)locked-=size;
        (x.protected_now?stable:probation).erase(x.pos);
        resident.erase(k);used-=size;
    }
    void insert(int k,bool slow){
        if(has(k)){if(slow)pin(k,true);else touch(k);return;}
        int bytes=past.at(k).bytes;
        if(bytes>capacity||(!slow&&locked+bytes>capacity))return;
        while(used+bytes>capacity){
            if(!probation.empty())evict(probation.back());
            else {assert(slow&&!stable.empty());evict(stable.back());}
        }
        probation.push_front(k);resident.emplace(k,Resident{false,probation.begin()});
        used+=bytes;total_written+=bytes;
        if(slow){slow_writes++;pin(k,true);}else fast_writes++;
        peak=std::max(peak,(long long)used);
        assert(used<=capacity && locked<=used && resident.size()==stable.size()+probation.size());
    }
    void put_slow(int k){insert(k,true);}
    // Eligible content exists at this station only after an actual finish.
    void finish(int k,int size=1,bool admit=true){
        if(k<0||mode=="off")return;
        Stat &x=past[k];
        if(!x.count)x.bytes=size;
        assert(size==x.bytes && size>0);
        if(x.count){repeat++;within+=(x.last==frames);}
        if(x.last!=frames){x.seen++;x.in_frame=0;x.last=int(frames);active.push_back(k);}
        x.count++;x.in_frame++;all++;
        if(mode=="slow"||mode=="rank")return;
        if(has(k)){touch(k);return;}
        // A second use earns admission. No separate physical partitions.
        if(admit&&(mode=="lru"||x.count>=2))insert(k,false);
    }
    int bytes(int k)const{return past.at(k).bytes;}
    std::vector<int> refresh(){
        if(mode=="dual"&&repeat)short_share=.5*short_share+.5*double(within)/repeat;
        if(mode=="fixed")short_share=.5;
        std::vector<int> plan;
        if(mode=="dual"||mode=="fixed"||mode=="slow"||mode=="rank"){
            struct Candidate{double value;int k;};
            std::vector<Candidate> cand;
            auto offer=[&](int k){
                auto &x=past.at(k);
                const int step=int(frames)-x.last_freq;
                assert(step>0);
                x.freq=std::ldexp(x.freq,-std::min(1024,step));
                if(x.last==frames)x.freq+=.5*x.in_frame/std::max(1LL,all);
                x.last_freq=int(frames);
                if(mode=="rank"){
                    if(x.last==frames)cand.push_back({double(x.in_frame)/x.bytes,k});
                }else{
                    // Two-scale modes protect objects seen in more than one epoch.
                    if(mode!="slow"&&x.seen<2)return;
                    double net=.08*x.freq/x.bytes-(has(k)?0.:.01/capacity);
                    if(net>0)cand.push_back({net,k});
                }
            };
            for(int k:active)offer(k);
            for(int k:stable)if(past.at(k).last!=frames)offer(k);
            std::sort(cand.begin(),cand.end(),[](auto a,auto b){
                return a.value!=b.value?a.value>b.value:a.k<b.k;
            });
            int target=(mode=="slow"||mode=="rank")?capacity:int(capacity*.8*(1.-short_share));
            int budget=mode=="rank"?capacity:int(.08*capacity);
            int remain=target;
            // Retain the recency ordering of non-selected items. Selected
            // resident objects move to the protected list at zero write cost.
            while(!stable.empty())pin(stable.back(),false);
            for(auto a:cand){
                int n=bytes(a.k);
                if(n>remain)continue;
                if(has(a.k))pin(a.k,true);
                else{
                    if(n>budget)continue;
                    plan.push_back(a.k);proposal_units+=n;budget-=n;
                }
                remain-=n;
            }
            if(mode=="rank")while(!probation.empty())evict(probation.back());
            protected_sum+=target-remain;
            assert(locked<=target&&remain>=0&&budget>=0);
        }
        repeat=within=all=0;active.clear();frames++;
        return plan;
    }
};
