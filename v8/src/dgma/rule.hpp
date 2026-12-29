#pragma once
#include <algorithm>
#include <cmath>
#include <array>
#include <numeric>
#include <cassert>
namespace dgma {
constexpr int N=10,K=10,D=75,A=110;
struct Request{
    int n=0;
    double mc[K]{},kb[K]{},due=0.;
    // Seconds, MHz, kB, Mbps. Indices cyclic relative to the agent.
    void observation(float* x,int d,const double* f,const double* cpu,double lane,
                     double prop,double bw,bool raw) const {
        std::fill(x,x+D,0.f);
        double s=0.,largest=0.;
        for(int k=0;k<n;k++){
            s+=mc[k];largest=std::max(mc[k],largest);
            x[k]=mc[k]/600.;x[10+k]=kb[k]/260.;
        }
        for(int k=0;k<n;k++)x[20+k]=(1.+1.+mc[k]/largest)/3.;
        for(int j=0;j<N;j++){
            int v=(j+d)%N;
            x[30+j]=f[v]/8000.;
            x[40+j]=std::min(3.,cpu[v]);
            x[50+j]=std::min(3.,cpu[v]+400./f[v]+(j?prop+1.6/bw:0.));
            x[60+j]=std::min(3.,j?lane+1.6/bw:0.);
        }
        x[70]=std::min(3.,due);x[71]=s/f[d];x[72]=std::min(3.,10./bw);
        x[73]=n*.1;x[74]=raw?1.:0.;
    }
};
// Project the 10-agent simultaneous decisions onto non-preemptive reservations.
template<class F>
void schedule(const Request* jobs,const float* action,bool raw,F execute){
    struct Event {int d,k;float allocation;};
    std::array<Event,N*K> list;
    int count=0;
    for(int d=0;d<N;d++)for(int k=0;k<jobs[d].n;k++)
        list[count++]={d,k,action[d*A+100+k]};
    // Sorting positive resource logits is equivalent to sorting the
    // normalized shares on a given CPU (normalization is common).
    std::sort(list.begin(),list.begin()+count,[](const auto& a,const auto& b){
        if(a.allocation!=b.allocation)return a.allocation>b.allocation;
        return a.d!=b.d?a.d<b.d:a.k<b.k;
    });
    for(int h=0;h<count;h++){
        auto e=list[h];int d=e.d,k=e.k,v=d;
        float best=-1e30f;
        for(int j=0;j<N;j++){
            int u=(j+d)%N;
            float score=action[d*A+k*N+j];
            if(!raw)score-=float(execute(d,k,u,false)/.06);
            if(score>best){best=score;v=u;}
        }
        execute(d,k,v,true);
    }
}
}
