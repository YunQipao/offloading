#include "common.hpp"
#include "engine7.hpp"
int main(){
    for(int bw:{5,10,25,100,1000}){
        Net n;n.shared=true;n.nodes=10;n.mbps=bw;
        n.mhz.fill(3500);n.prop.fill(10000);
        Common a(n,0,288);
        assert(a.fetch(0,9,200,0)&&!a.fetch(0,2,200,0));
        a.advance(1);
        assert(!a.has(0,9)&&a.busy(0));
        i64 first=n.wire(32)+n.wire(200)+10000;
        assert(a.send(2,0,1,200)==first);
        assert(a.send(1,0,1,200)==first+n.wire(200));
        assert(a.send(2,3,1,200)==1+n.wire(200)+10000);
        i64 arrival=n.wire(600)+10000;
        a.advance(arrival-1);assert(!a.has(0,9));
        a.advance(arrival);assert(a.has(0,9)&&!a.busy(0));
        assert(a.stats.peak_us==n.wire(32)-1&&a.stats.direct_us==a.stats.peak_us);
        assert(a.stats.bg_kb==200&&a.stats.fg_kb==600);
        assert(a.remaining(0,SPAN)==288&&a.remaining(0,0)==88);
        // The same two foreground reservations through the original v6 kernel.
        seven::Store c(3600,"dual");c.finish(9,200);c.finish(9,200);c.evict(9);
        seven::Inbound p;p.pending.push_back({9,200,0});p.issued=200;
        Scheduler<10> kernel(n,Policy{"test",true,true,0,true},nullptr);
        auto &st=kernel.st;auto &wire=st.wire[0][0];Costs cost;
        p.send_until(1,wire,n,0,32);
        st.bg_start[0]=p.beginning;st.bg_end[0]=p.busy;
        assert(kernel.send(st,2,0,1,200,cost,nullptr)==first);
        assert(kernel.send(st,1,0,1,200,cost,nullptr)==first+n.wire(200));
        assert(kernel.send(st,2,3,1,200,cost,nullptr)==1+n.wire(200)+10000);
        p.send_until(arrival,wire,n,0,32);
        p.complete(c,arrival-1);assert(!c.has(9));
        p.complete(c,arrival);assert(c.has(9));
        assert(st.direct_hold==a.stats.direct_us&&p.work==a.stats.bg_us&&wire==a.lane[0]);
        c.expire(arrival+TTL);a.advance(arrival+TTL);
        assert(!c.has(9)&&!a.has(0,9));
    }
    cout<<"Matched v6 and baseline transfer calendars at five rates, credits and TTL passed\n";
}
