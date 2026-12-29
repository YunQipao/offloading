#include "dgma8.hpp"
#include <iostream>
int main(){
    float states[2][10][dgma::D],pred[2][10][dgma::A];
    std::ifstream oracles("src/dgma/oracle.bin",std::ios::binary);
    oracles.read(reinterpret_cast<char*>(states),sizeof states);
    oracles.read(reinterpret_cast<char*>(pred),sizeof pred);
    assert(oracles&&oracles.peek()==EOF);
    auto &actor=dgma::policy();
    double error=0;
    for(int m=0;m<2;m++)for(int d=0;d<10;d++){
        float a[dgma::A]{};
        actor.forward(d,states[m][d],a);
        for(int i=0;i<dgma::A;i++){
            assert(std::isfinite(a[i]));
            error=std::max(error,std::abs(double(a[i])-pred[m][d][i]));
        }
    }
    assert(error<1e-4);
    std::cout<<"2200 actor outputs. Maximum absolute discrepancy "<<error<<std::endl;
    Net net;
    net.nodes=10;net.shared=true;net.mbps=25;
    Jobs q;
    for(int d=0;d<10;d++){
        net.prop[d]=20000;net.mhz[d]=4000+250*d;
        for(int u=0;u<2;u++){
            Job j{};
            j.dst=d;j.n=8;j.at=WARM;j.due=WARM+1000000;
            for(int k=0;k<8;k++){
                j.b[k]={d*10+k,400,200,0,false};j.mc+=400;
            }
            q.push_back(j);
        }
    }
    for(int mode=0;mode<2;mode++){
        DGMA8 agent(net,1,3600);
        agent.raw=mode;
        auto t=Clock::now();
        for(int i=0;i<100;i++)agent.batch(q,WARM,0);
        agent.drain();
        double us=elapsed_ns(t)*1e-3/(q.size()*100);
        auto &a=agent.stats;
        assert(a.base_mc==int(q.size())*100*3200);
        assert(a.base_mc==agent.total_mc&&a.offsite>0);
        assert(a.offsite*200==a.fg_kb&&a.fg_us==a.offsite*net.wire(200));
        assert(agent.finish_us.size()==q.size()*100);
        std::cout<<"raw="<<mode<<" us/job="<<us<<" offsite="<<a.offsite<<std::endl;
    }
}
