#include "zhu7.hpp"
Job one(i64 t,int d,int key,int mc=400,int kb=200){
    Job j{};j.at=t;j.dst=d;j.due=t+SECOND;j.n=1;j.mc=mc;j.b[0]={key,mc,kb};
    return j;
}
int main(){
    Net n;n.nodes=10;n.shared=true;n.mbps=10;
    for(int v=0;v<10;v++){n.mhz[v]=4000;n.prop[v]=10000;}
    i64 t=WARM;
    Zhu7 a(n,1,0,false);
    a.batch({one(t,0,0),one(t,1,0),one(t,1,0)},t,SECOND);
    assert(a.stats.queries==1&&a.stats.joins==2&&a.stats.hits==0&&a.stats.base_mc==400);
    assert(a.stats.fg_kb==200&&a.stats.writes_kb==200);
    assert(a.finish_us[0]==t+106250&&a.finish_us[1]==t+276250&&a.finish_us[1]==a.finish_us[2]);
    a.batch({one(t+SECOND,1,0)},t+SECOND,SECOND);
    assert(a.stats.hits==1&&a.stats.queries==2&&a.stats.writes_kb==200);
    a.batch({one(t+TTL+SECOND,1,0)},t+TTL+SECOND,SECOND);
    assert(a.stats.hits==1&&a.stats.queries==3&&a.stats.writes_kb==400);
    a.drain();
    Zhu7 b(n,1,200);
    Jobs group(10,one(t,0,0));
    b.batch(group,t,SECOND);
    assert(!b.stats.pre_count&&b.stats.writes_kb==200);
    b.batch({},t+SPAN,SECOND);
    // Object expired at t+SPAN + 106250. The next period can afford a refresh.
    assert(b.stats.pre_count==1&&b.stats.writes_kb==400&&b.stats.pre_mc==400);
    b.drain();
    Zhu7 c(n,1,0,false);
    c.batch({one(t,0,2)},t,50000);
    assert(c.stats.writes_kb==0);
    c.batch({one(t+50000,0,2)},t+50000,50000);
    assert(!c.stats.hits&&c.stats.base_mc==800);
    c.drain();assert(c.stats.writes_kb>=200);
    // LPT schedules a short task first, using its own entry station when
    // CPU availability ties. Both jobs retain their original report index.
    Zhu7 lpt(n,1,0,false);
    lpt.batch({one(t,6,20,600),one(t,6,21,200)},t,SECOND);
    assert(lpt.finish_us[1]==t+56250&&lpt.finish_us[0]==t+212500);
    assert(!lpt.stats.offsite&&lpt.stats.queries==2);
    lpt.drain();
    // 10 lookups cost more than a 200 MC block. Algorithm 1 skips the
    // directory; a shared query policy must not silently replace its gate.
    Zhu7 skip(n,1,0,false);
    auto x=one(t,7,0);x.n=10;x.mc=2000;
    for(int i=0;i<10;i++)x.b[i]={i,200,200};
    skip.batch({x},t,SECOND);
    assert(skip.stats.queries==0&&skip.stats.base_mc==2000&&skip.stats.fg_kb==1800);
    assert(skip.finish_us[0]==t+1500000);
    skip.drain();
    Zhu7 r(n,1,0,true);RNG g(173);
    for(int step=0;step<250;step++){
        Jobs q;i64 time=t+step*200000LL;
        for(int j=0;j<15;j++)q.push_back(one(time,ui(g,0,9),ui(g,0,349)));
        r.batch(q,time,200000);
    }
    r.drain();
    assert(r.stats.dp_calls&&r.stats.dp_scaled&&r.stats.pre_count&&r.stats.peak_kb<=CAPACITY);
    assert(r.stats.pre_mc*5<=r.work_seen);
    cout<<"Zhu: paid hits, coalesced delivery, TTL, precompute, DP and credits OK\n";
}
