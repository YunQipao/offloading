#include "kernel.hpp"
int main(){
    Net n;n.nodes=3;n.B=true;n.mbps=8;n.shared=n.sender=true;n.input=50;
    n.prop.fill(10000);n.mhz.fill(4000);
    Scheduler<3> a(n,{"test",true,true,2,true},nullptr);
    Costs c;
    State<3> s;
    // Same source, distinct receivers. Different ports are full duplex.
    assert(a.send(s,0,1,0,100,c,nullptr)==110000);
    assert(a.send(s,0,2,0,100,c,nullptr)==210000);
    assert(a.send(s,1,0,0,100,c,nullptr)==110000);
    assert(a.send(s,2,1,0,100,c,nullptr)==210000);
    assert(s.sender_delay==100000 && s.all_tx==400);
    // 50 kB upload, CPU for 400 MC, 200 kB return, two 10 ms propagation legs.
    Job q{};q.dst=0;q.due=500000;q.n=1;q.b[0]={10,400,200};
    State<3> z;z.cpu[0]=1000000;c={};
    assert(a.block(z,q,q.b[0],0,false,0,c,nullptr)==370000);
    assert(z.uploaded==50 && z.all_tx==250 && c.base==400);
    assert(a.block(z,q,q.b[0],0,false,0,c,nullptr)==370000);
    assert(z.uploaded==50 && z.all_tx==250 && c.joins==1);
    q.b[0].cached=1u<<1;
    assert(a.block(z,q,q.b[0],0,false,0,c,nullptr)==570000);
    assert(z.uploaded==50 && z.all_tx==450 && c.hits==1);
    q.b[0].cached=1;
    assert(a.block(z,q,q.b[0],0,false,0,c,nullptr)==0);
    assert(z.all_tx==450 && c.hits==2);
    // Forced remote rescue. Its own input must arrive before CPU starts.
    State<3> m;m.budget=2000;m.cpu[0]=1000000;
    auto& root=m.get(10,true)->root;
    root.node=1;root.end=1000000;
    q.b[0].cached=0;c={};
    assert(a.block(m,q,q.b[0],0,false,2,c,nullptr)==370000);
    assert(m.copy_up==50 && m.uploaded==50 && m.all_tx==250 && c.extra==400);
    cout<<"robust transport tests passed\n";
}
