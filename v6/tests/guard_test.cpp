#include "controller.hpp"

namespace {
Net network(){
    Net net;
    net.nodes=10;net.B=true;net.mbps=10;
    net.mhz.fill(4000);net.prop.fill(15000);
    net.mhz[0]=1000;net.mhz[2]=8000;
    return net;
}
Job request(i64 due){
    Job x{};
    x.dst=1;x.app=1;x.at=0;x.due=due;
    x.mc=400;x.n=1;x.b[0]={71,400,50};
    return x;
}

void fallback(int search,int guard,int expected,i64 completion){
    // One root is still computing at 1 GHz. A local copy takes 100 ms.
    // A copy on station 2 takes 50 ms + 40 ms wire + 15 ms propagation.
    const Net net=network();
    Online<10> agent(net,{"test",0,search,guard>0,true,true,guard});
    agent.st.budget=1600;
    auto& root=agent.st.get(71,true)->root;
    root.node=0;root.owner=0;root.end=agent.st.cpu[0]=400000;
    Jobs batch{request(110000)};
    auto result=agent.run(batch,0,40000,true);
    assert(result.finish[0]==completion);
    assert(result.score.on==(expected>=0));
    assert(result.score.opens==(expected>=0));
    assert(agent.st.get(71,false)->copy.node==expected);
    assert(agent.tick.offers==1 && agent.tick.accepted==(expected>=0));
    assert(result.tries<=36 && agent.st.used*5<=agent.st.budget);
    assert(agent.st.cpu[1]==(expected==1?100000:0));
    assert(agent.st.cpu[2]==(expected==2?50000:0));
    assert(agent.st.wire[0][1]==(expected<0?440000:0));
}

void local_urgency(){
    const Net net=network();
    TailRisk<10> risk;
    State<10> base, candidate;
    constexpr i64 gap=40000;
    auto tight=request(110000);
    risk.record(Jobs{tight},net,0,gap);
    assert(risk.count[1]==1 && risk.tight[1]==1);
    candidate.cpu[1]=100000;
    assert(!risk.quote(candidate,base,net,0,gap,1).allow);
    candidate.cpu[1]=90000;
    assert(risk.quote(candidate,base,net,0,gap,1).allow);
    candidate.cpu[1]=90001;
    assert(!risk.quote(candidate,base,net,0,gap,1).allow);
    candidate.cpu[1]=0;candidate.cpu[3]=100000;
    assert(risk.quote(candidate,base,net,0,gap,1).allow);
    auto loose=request(6*gap+200000);
    loose.at=6*gap;
    risk.record(Jobs{loose},net,6*gap,gap);
    assert(risk.count[1]==1 && risk.tight[1]==0 && risk.total==100000);
    candidate.cpu[3]=0;candidate.cpu[1]=6*gap+100000;
    assert(risk.quote(candidate,base,net,6*gap,gap,1).allow);
    candidate.wire[2][3]=15*gap+1;
    assert(!risk.quote(candidate,base,net,6*gap,gap,100).allow);
    base=candidate;
    assert(risk.quote(candidate,base,net,6*gap,gap,1).cost==0);
    assert(!risk.quote(candidate,base,net,6*gap,gap,0).allow);
}

void monotone(){
    const Net net=network();
    TailRisk<10> risk;
    RNG rng(5006);
    constexpr i64 gap=40000;
    risk.record(Jobs{request(110000)},net,0,gap);
    int yes=0,no=0;
    for(int i=0;i<20000;i++){
        State<10> base,candidate;
        for(int v=0;v<10;v++){
            base.cpu[v]=ui(rng,0,8*gap);
            candidate.cpu[v]=base.cpu[v]+ui(rng,0,gap);
            candidate.wire[v][(v+1)%10]=ui(rng,0,6*gap);
        }
        int gain=ui(rng,1,4);
        auto first=risk.quote(candidate,base,net,0,gap,gain);
        first.allow?yes++:no++;
        assert(!first.allow || risk.quote(candidate,base,net,0,gap,gain+1).allow);
        assert(!first.allow || first.cost<gain*gap);
        candidate.cpu[1]+=ui(rng,0,2*gap);
        candidate.wire[3][4]+=ui(rng,0,6*gap);
        auto next=risk.quote(candidate,base,net,0,gap,gain);
        assert(next.cost>=first.cost && (first.allow || !next.allow));
    }
    assert(yes && no);
}

void whole_tasks(){
    Jobs q(4,request(110000));
    Result original(4),candidate(4);
    original.finish={110000,200000,200000,300000};
    candidate.finish={110001,110000,100000,300001};
    original.score.on=1;candidate.score.on=2;
    TaskDelta delta(q,original,candidate);
    assert(delta.rescued==2 && delta.harmed==1 && delta.peak==300001);
}
}

int main(){
#ifdef NDEBUG
#error "Assertions required for v6 tests"
#endif
    whole_tasks();
    local_urgency();
    monotone();
    fallback(2,4,-1,455000); // final veto discards the fastest option
    fallback(4,4,2,105000);  // an alternate site remains feasible
    fallback(4,0,1,100000);
    cout<<"v6 task pairing, risk monotonicity and alternate-site fallback passed\n";
}
