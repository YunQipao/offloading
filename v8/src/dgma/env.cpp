#include "rule.hpp"
using namespace dgma;
extern "C" void transition(int B,const float *xs,const float *actions,float *out,double *buckets,int *mapping){
    for(int b=0;b<B;b++,xs+=N*D,actions+=N*A,out+=2*N,buckets+=2*N){
        Request jobs[N];
        double f[N],cost[N]{};
        auto cpu=buckets;auto lane=cpu+N;
        const bool raw=xs[74]>0;
        const double bw=10./xs[72];
        for(int d=0;d<N;d++){
            f[d]=8000.*xs[30+d];
            auto x=xs+D*d;
            jobs[d].n=std::lround(x[73]*10);
            for(int k=0;k<jobs[d].n;k++){
                jobs[d].mc[k]=std::round(600.*x[k]);
                jobs[d].kb[k]=std::round(260.*x[10+k]);
            }
        }
        double arrival[N]{};
        schedule(jobs,actions,raw,[&](int d,int k,int v,bool commit){
            auto finish=cpu[v]+jobs[d].mc[k]/f[v];
            auto tx=v==d?0.:jobs[d].kb[k]*.008/bw;
            auto edge=std::max(lane[d],finish)+tx;
            auto result=d==v?finish:edge+.02;
            if(commit){
                mapping[(b*N+d)*K+k]=v;
                cpu[v]=finish;
                if(v!=d)lane[d]=edge;
                arrival[d]=std::max(result,arrival[d]);
                // kappa f^3 t for local work. 2 W per returned transmission
                // substitutes for the absent radio upload in this benchmark.
                cost[d]+=d==v?.1*std::pow(f[d]*.001,3.)*jobs[d].mc[k]/f[d]:2*tx;
            }
            return result;
        });
        for(int d=0;d<N;d++){
            auto x=xs+D*d;
            double local=x[71];
            out[d]=local>0?1.-.5*(arrival[d]/local+cost[d]/(.1*std::pow(f[d]*.001,3.)*local)):0.;
            out[d+N]=arrival[d]<=x[70]&&local>0;
        }
    }
}
