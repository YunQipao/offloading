#include "engine.hpp"
using namespace six;
int main(){
    for(int rate:{5,10,25,100})for(bool fifo:{false,true}){
        Net n;n.B=true;n.shared=true;n.nodes=10;n.mbps=rate;n.prop.fill(10000);n.mhz.fill(4000);
        Online<10> w(n,{"test",0,0,false});
        auto& nic=w.st.wire[0][0];
        // A previous foreground job owns this interface for 20 more seconds.
        Dual c(storage,"slow");
        constexpr int bytes=255;
        c.finish(7,bytes);
        Inbound pipe;
        nic=20*SECOND;pipe.offer(c,n,0,0,nic,fifo);
        i64 at=fifo?SECOND:20*SECOND+1;
        if(!fifo)pipe.send_until(at,nic,n,0,chunk);
        assert(!c.has(7));
        w.st.bg_end[0]=pipe.busy;w.st.bg_start[0]=pipe.beginning;
        Costs cost;
        w.send(w.st,1,0,at,90,cost,nullptr);
        assert(w.st.direct_hold==(fifo?n.wire(bytes):n.wire(chunk)-1));
        w.send(w.st,1,0,at,90,cost,nullptr);
        assert(w.st.direct_hold==w.st.peak_block);
        pipe.send_until(30*SECOND,nic,n,0,chunk);
        i64 arrives=pipe.installing.front().first;
        pipe.complete(c,arrives-1);assert(!c.has(7));
        pipe.complete(c,arrives);assert(c.has(7)&&pipe.delivered==bytes);
        assert(pipe.issued==pipe.bytes&&pipe.slow==bytes&&w.st.all_tx==180);
    }
    cout<<"8 direct-blocking, visibility and conservation cases OK"<<endl;
}
