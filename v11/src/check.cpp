#include "policy.hpp"
using namespace top9;
int main(){
    Config c;c.n=2;c.mbps=8;c.prop=0;
    State st(2);
    vector<Job> j{{0,50,{{7,100,10,10,0}}}};
    F=Flags{};F.own=true;F.he=true;F.dup=F.share=false;
    F.placement[{0,0}]=1;
    auto p=[&](bool gate){return Planner(j,c,st,0,gate,"hecache").solve();};
    auto x=p(false);
    assert(x.good==0&&x.rejected.empty()&&x.stats.up==10&&x.stats.base==100&&!x.stats.down);
    assert(x.state.res[3].tail(0)==110);
    auto y=p(true);
    assert(y.good==0&&y.rejected.size()==1&&!y.stats.up&&!y.stats.base&&y.state.live.empty());
    for(auto& z:y.state.res)assert(z.slots.empty());
    st.res[3].add(0,60);
    auto z=p(false);assert(z.stats.up==10&&!z.stats.base&&!z.stats.down);
    st.res[2].add(0,50);
    auto w=p(false);assert(!w.stats.up&&!w.stats.base&&!w.stats.down);
    F=Flags{};
    j[0].due=500;j.push_back(j[0]);st=State(2);
    auto m=Planner(j,c,st,0,true,"edf").solve();
    assert(m.good==2&&m.stats.base==100&&m.stats.joins==1);
    F.share=F.dup=false;
    auto n=Planner(j,c,st,0,true,"edf").solve();
    assert(n.good==2&&n.stats.base==200&&!n.stats.joins);
}
