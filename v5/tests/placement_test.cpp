#include "pricing.hpp"
#include <iostream>

int main(){
    RNG rng(5549);
    // Evaluate value from scratch, not by accumulating each station's deltas.
    for(int trial=0;trial<10000;++trial){
        int n=ui(rng,1,10), N=ui(rng,1,100);
        Placement p(n,N);
        array<int,10> cap{},left{};
        vector<int> sizes(N),cls(N),cnt(N),keys;
        for(int v=0;v<n;v++)left[v]=cap[v]=ui(rng,40,400);
        for(int k=0;k<N;k++){
            sizes[k]=ui(rng,1,60);
            keys.push_back(k);cnt[k]=ui(rng,1,100);
            for(int v=0;v<n;v++)if(left[v]>=sizes[k]&&ur(rng)<.15){
                p.mask[k]|=(1<<v);left[v]-=sizes[k];
            }
        }
        array<double,5> den{double(accumulate(cnt.begin(),cnt.end(),0))};
        p.observe(cnt,keys,cls,den);
        const auto old=p.mask;
        double eta=ur(rng)*.10,bound=trial%2?.08:1.;
        auto value=[&](){
            double total=0;
            for(int k=0;k<N;k++){
                if(p.mask[k])total+=p.memory[k]*.06;
                for(int v=0;v<n;v++)if(p.mask[k]&(1<<v)){
                    total+=p.memory[k]*.02/n;
                    if(!(old[k]&(1<<v)))total-=eta*sizes[k]/cap[v];
                }
            }
            return total;
        };
        double before=value();
        int changed=p.update(sizes,cap,[&](int k,int,bool copy){
            return p.memory[k]*(.02/n+(copy?0.:.06));
        },eta,bound,trial%n);
        assert(value()+1.e-12>=before&&(!changed||value()>before));
        for(int v=0;v<n;v++){
            int used=0,added=0;
            for(int k=0;k<N;k++)if(p.mask[k]&(1<<v)){
                used+=sizes[k];
                if(!(old[k]&(1<<v)))added+=sizes[k];
            }
            assert(used<=cap[v]&&added<=floor(bound*cap[v]));
        }
    }
    cout<<"10000 placement trials passed"<<endl;
}
