#include "guard.hpp"
int main(){
    Net net;net.nodes=10;
    using S=State<10>;
    using History=deque<pair<i64,i64>>;
    S wait,trial;
    constexpr i64 gap=1000,now=10000;
    History low{{now,2000}},high{{now,11000}};
    auto test=[&](int mode,i64 gain,const History& h){
        return risk_allow(mode,trial,wait,net,h,now,gap,gain);
    };
    trial.cpu[0]=now+gap;
    assert(test(1,1,high) && !test(1,0,high));
    wait.cpu[0]=trial.cpu[0]=now+8*gap;
    assert(test(1,1,high)); // Existing backlog is not incremental damage.
    trial.cpu[0]+=gap+1;
    assert(!test(1,100,low)); // Even many rescues cannot bypass the cap.
    trial=wait=S{};
    trial.wire[0][1]=now+3*gap+1;
    assert(!test(1,100,low) && test(3,1,high));
    trial=wait=S{};
    trial.cpu[0]=trial.cpu[1]=now+gap+750;
    assert(test(1,1,low) && !test(2,1,low) && !test(1,1,high) && test(1,2,high));
    RNG g(25043);
    for(int k=0;k<20000;k++){
        trial=wait=S{};
        for(int j=0;j<5;j++){
            int v=ui(g,0,9),u=(v+ui(g,1,9))%10;
            if(j<2){
                wait.cpu[v]=now+ui(g,0,3000);
                trial.cpu[v]=wait.cpu[v]+ui(g,0,1200);
            }else{
                wait.wire[v][u]=now+ui(g,0,3000);
                trial.wire[v][u]=wait.wire[v][u]+ui(g,0,2300);
            }
        }
        int gain=ui(g,1,3);
        assert(test(2,gain,low)==test(1,gain,high));
        assert(!test(1,gain,high)||test(1,gain,low));
        assert(!test(1,gain,low)||test(1,gain+1,low));
        assert(!test(1,gain,low)||test(3,gain,low));
    }
    cout<<"guard checks passed, including 20000 monotonicity trials\n";
}
