#pragma once
#include "kernel.hpp"

// A local urgency estimate, with no information about future jobs.
// Time is measured in microseconds. All quotes are relative to the original
// no-copy calendar, not to the previously inspected candidate.
template<int M> struct TailRisk {
    struct Frame {
        i64 at, work;
        array<int,M> tasks{}, urgent{};
    };
    deque<Frame> recent;
    array<int,M> count{}, tight{};
    i64 total=0;
    double utilization=0;
    template<class Batch>
    void record(const Batch& jobs,const Net& net,i64 t,i64 gap){
        assert(gap>0 && net.nodes>0 && net.nodes<=M);
        while(!recent.empty() && recent.front().at<=t-6*gap){
            const auto& x=recent.front();
            total-=x.work;
            for(int v=0;v<net.nodes;v++){
                count[v]-=x.tasks[v];tight[v]-=x.urgent[v];
            }
            recent.pop_front();
        }
        Frame f{t,0};
        for(const auto& j:jobs){
            int v=j.dst;
            i64 own=net.cpu(j.mc,v);
            f.work+=own;f.tasks[v]++;
            f.urgent[v]+=j.due-t-own<=gap/2;
        }
        recent.push_back(f);total+=f.work;
        for(int v=0;v<net.nodes;v++){
            count[v]+=f.tasks[v];tight[v]+=f.urgent[v];
        }
        i64 steps=1+(t-recent.front().at)/gap;
        utilization=min(1.,double(total)/(steps*net.nodes*gap));
    }
    struct Quote { bool allow; double cost; };
    Quote quote(const State<M>& x,const State<M>& baseline,const Net& net,
                i64 t,i64 gap,i64 gain) const {
        if(gain<=0)return {false,0};
        i64 peak=0,sum=0;
        double cpu=0;
        bool safe=true;
        auto tail=[&](i64 after,i64 before){return max(0LL,after-max(t+gap,before));};
        for(int v=0;v<net.nodes;v++){
            i64 delta=tail(x.cpu[v],baseline.cpu[v]);
            double urgency=count[v]?double(tight[v])/count[v]:0.;
            if(delta>(2.5-1.25*urgency)*gap)safe=false;
            cpu+=delta*(.20+.15*utilization+.15*urgency);
            for(int u=0;u<net.nodes;u++)if(u!=v){
                i64 delay=tail(x.wire[v][u],baseline.wire[v][u]);
                sum+=delay;peak=max(peak,delay);
            }
        }
        int links=max(1,net.nodes-1);
        double wire=.5*(peak+double(sum)/net.nodes)/links;
        double cost=cpu+wire;
        return {safe && peak<=8*gap && cost<double(gain)*gap,cost};
    }
};

struct TaskDelta {
    int rescued=0,harmed=0;
    i64 peak=0;
    template<class Batch>
    TaskDelta(const Batch& jobs,const Result& baseline,const Result& candidate) {
        for(size_t j=0;j<jobs.size();j++){
            bool a=baseline.finish[j]<=jobs[j].due, b=candidate.finish[j]<=jobs[j].due;
            rescued+=b&&!a;
            harmed+=a&&!b;
            peak=max(peak,candidate.finish[j]-jobs[j].at);
        }
        assert(rescued-harmed==candidate.score.on-baseline.score.on);
    }
};
