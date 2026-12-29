#pragma once
#include "kernel.hpp"

// Compare only *additional* tail reservations with the no-copy plan. CPU
// occupies a server. Traffic on different directed links can run in parallel.
template<int M>
bool risk_allow(int mode, const State<M>& candidate, const State<M>& wait,
                const Net& net, const deque<pair<i64,i64>>& history,
                i64 release, i64 gap, i64 rescued) {
    assert(mode>=1 && mode<=3 && gap>0 && net.nodes>0 && net.nodes<=M);
    if (rescued<=0) return false;
    const i64 horizon=release+gap;
    const auto extra=[&](i64 t, i64 base) {
        return max(0LL, t-max(horizon,base));
    };
    i64 cpu=0, wire=0, peak=0;
    for(int v=0;v<net.nodes;v++) {
        i64 x=extra(candidate.cpu[v],wait.cpu[v]);
        if(x>gap) return false;
        cpu+=x;
        if(mode==3) continue;  // CPU-only ablation
        for(int u=0;u<net.nodes;u++) if(v!=u) {
            i64 d=extra(candidate.wire[v][u],wait.wire[v][u]);
            if(d>2*gap) return false;
            peak=max(peak,d);
            wire+=d;
        }
    }
    if(cpu==0 && wire==0) return true;
    i64 work=0;
    for(const auto& x:history) {
        assert(x.first<=release && x.first>release-6*gap && x.second>=0);
        work+=x.second;
    }
    const i64 n=history.empty()?1:1+(release-history.front().first)/gap;
    double load=min(1.,double(work)/(double(n)*net.nodes*gap));
    // At least a quarter price under light traffic. Full price at capacity.
    double price=mode==2 ? 1. : .25+.75*load;
    double network=max(peak*.5, double(wire)/max(1,net.nodes-1));
    return price*(cpu+network)<double(rescued)*gap;
}
