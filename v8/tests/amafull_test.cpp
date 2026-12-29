#include "amadeo8.hpp"
#ifdef NDEBUG
#error Tests require assertions
#endif

// Table II scale, section VI-C checks. Reconstructed topology. Nodes 0..15
// are leaves, 16..23 their parents, 24..27 a mesh of roots, 28 a border,
// 29 the external cloud. One data provider per task.
int main(){
    constexpr int M=1000,C=29;
    vector<vector<int>> hops(C,vector<int>(C,100));
    auto edge=[&](int a,int b){hops[a][b]=hops[b][a]=1;};
    for(int i=0;i<C;i++){
        hops[i][i]=0;
        if(i<16)edge(i,16+i/2);
        else if(i<24)edge(i,24+(i-16)/2);
        else if(i<28)for(int j=i+1;j<=28;j++)edge(i,j);
    }
    for(int k=0;k<C;k++)for(int i=0;i<C;i++)for(int v=0;v<C;v++)
        hops[i][v]=min(hops[i][v],hops[i][k]+hops[k][v]);
    vector<double> mu;
    for(int i=0;i<C;i++)mu.push_back(i<16?250.:i<24?500.:1000.);
    mu.push_back(20000.);
    cout<<"seed,lambda,alpha,ttl_ms,guard,traffic_mb_hop_s,cloud_pct,edge_hit_pct,delay_violation_keys\n"
        <<setprecision(12);
    for(int seed=48000;seed<48200;seed++){
        RNG g(seed);
        vector<amadeo8::Task> base;
        for(int j=0;j<M;j++){
            int src=ui(g,0,15);
            vector<double> dist;
            for(int v=0;v<C;v++)dist.push_back(10.*max(1,hops[src][v]));
            dist.push_back(140.);
            base.push_back({1.,-log(1.-ur(g)),-10.*log(1.-ur(g)),
                            .01+.09*ur(g),std::move(dist)});
        }
        for(double alpha:{0.,.8,1.2}){
            vector<double> w;
            for(int j=1;j<=M;j++)w.push_back(pow(j,-alpha));
            const double sum=accumulate(w.begin(),w.end(),0.);
            for(int ms:{0,500,1000}){
                if(ms!=500&&alpha!=.8)continue;
                for(int lambda:{100,1000,2000}){
                    auto tasks=base;
                    for(int j=0;j<M;j++){
                        tasks[j].ttl*=.001*ms;
                        tasks[j].rate=lambda*w[j]/sum;
                    }
                    for(int guard:{0,1}){
                        auto plan=amadeo8::native(tasks,mu,10.,guard);
                        double cost=0,cloud=0,hits=0;
                        int violations=0;
                        for(int j=0;j<M;j++){
                            const auto& a=tasks[j];
                            int v=plan.node[j];assert(v>=0&&v<=C);
                            auto slack=mu[v]/10.-plan.load[v];
                            assert(slack>0.);
                            violations+=(1./slack>a.delay);
                            cost+=a.data(v);
                            if(v==C)cloud+=a.rate;
                            else hits+=a.rate-a.demand();
                        }
                        assert(!guard||violations==0);
                        assert(cloud>=0&&hits>=0&&cloud+hits<=lambda+1.e-8);
                        cout<<seed<<','<<lambda<<','<<alpha<<','<<ms<<','<<guard<<','
                            <<cost<<','<<100.*cloud/lambda<<','<<100.*hits/lambda<<','
                            <<violations<<'\n';
                    }
                }
            }
        }
    }
}
