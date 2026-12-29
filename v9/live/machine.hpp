#pragma once
#include "runtime.hpp"
namespace live9 {
enum Kind {PACK,ASK,UPLOAD,RETURN,FILL};
struct Op {
    Kind kind;int k,u,v,len;
    Ref in,out;
    int pos=0;T order=0;
    T start=-1,next=0;
    bool active=false;
    bool is_cpu() const{return kind<=ASK;}
    int take() const{return min(chunk,len-pos);}
};
struct Machine{
    T epoch=0;
    int rate;
    list<Op> ops,bg;
    array<T,5> count{},amount{},cpu_ns{};
    T interruptions=0,waiting_us=0,blocked=0;
    T now()const{return (ns()-epoch)/1000;}
    T wire(int n)const{return (n*8LL+rate-1)/rate;}
    explicit Machine(int rate):rate(rate){}
    Ref add(Kind kind,int k,int u,int v,Ref src){
        assert(src&&((kind<=ASK)==(u==v)));
        int len=(kind==UPLOAD||kind==ASK)?B:int(expected[k].size());
        auto out=make_shared<Data>();
        if(kind>ASK)out->z.resize(len);
        (kind==FILL?bg:ops).push_back({kind,k,u,v,len,src,out});
        return out;
    }
    // Current queues only, in committed order. No future arrival is consulted.
    vector<top9::Site> quote(T t){
        vector<top9::Site> sites(N,{t,t,t});
        for(auto& o:bg)if(o.active){
            sites[o.u].tx=sites[o.v].rx=max(t,o.next);
        }
        for(auto& o:ops){
            auto ready=o.in->ready>=0?t:max(t,o.in->eta);
            auto& u=sites[o.u];auto& v=sites[o.v];
            if(o.is_cpu()){
                T span=o.kind==PACK?cost[o.k]:lookup[o.k];
                u.cpu=o.out->eta=o.active?max(t,o.start+span):max(ready,u.cpu)+span;
            }else{
                u.tx=v.rx=o.out->eta=o.active?max(t,o.start+wire(o.len)):max({ready,u.tx,v.rx})+wire(o.len);
            }
        }
        return sites;
    }
    void begin(Op& o){
        assert(!o.active&&o.in->ready>=0);
        o.start=now();o.active=true;
        if(o.is_cpu()){
            Header h{int(o.kind),o.k,B,0,0};
            auto &b=o.in->z;assert(b==input[o.k]->z);
            int fd=worker[o.u].fd;send_all(fd,&h,sizeof h);send_all(fd,b.data(),b.size());
        }else{
            assert(int(o.in->z.size())==o.len);
            o.next=o.start+wire(o.take());
        }
    }
    void collect(Op& o){
        auto fd=worker[o.u].fd;
        Header h;recv_all(fd,&h,sizeof h);
        assert(h.k==o.k&&h.kind==o.kind&&h.spent>0);
        if(o.kind==PACK){
            assert(h.len==o.len);
            o.out->z.resize(o.len);recv_all(fd,o.out->z.data(),o.len);
            assert(o.out->z==expected[o.k]);
        }else assert(h.len==0&&h.crc==fingerprints[o.k]);
        o.out->ready=now();cpu_ns[o.kind]+=h.spent;
    }
    void segment(Op& o){
        auto &s=socket_at[o.v];int n=o.take();
        assert(o.in->ready>=0&&o.u!=o.v&&n>0);
        send_all(s.tx,o.in->z.data()+o.pos,n);
        recv_all(s.rx,o.out->z.data()+o.pos,n);
        o.pos+=n;amount[o.kind]+=n;
        if(o.pos==o.len){
            assert(o.out->z==(o.kind==UPLOAD?input[o.k]->z:expected[o.k]));
            o.out->ready=now();
        }else if(o.kind==FILL){
            o.active=false;
        }else o.next=o.start+wire(o.pos+o.take());
    }
    // One non-preemptive FIFO per resource, with background transfers
    // preemptible at a 4 KiB boundary. Full duplex, no link bypass.
    array<pollfd,N> pf{};
    void reap(){
        for(auto* queue:{&ops,&bg})for(auto it=queue->begin();it!=queue->end();){
            auto& o=*it;
            if(o.active){
                if(o.is_cpu()){
                    if(pf[o.u].revents&POLLIN){collect(o);pf[o.u].revents=0;}
                }else if(now()>=o.next)segment(o);
            }
            if(o.out->ready>=0){
                count[o.kind]++;it=queue->erase(it);
            }else ++it;
        }
    }
    void pump(T wake){
        array<bool,N> core{},tx{},rx{},busy_tx{},busy_rx{};
        array<T,N> bt{},br{};
        for(auto& p:pf)p={-1,POLLIN,0};
        for(auto& o:bg)if(o.active){
            assert(!busy_tx[o.u]&&!busy_rx[o.v]);
            busy_tx[o.u]=busy_rx[o.v]=true;
            bt[o.u]=br[o.v]=o.next;
            wake=min(wake,o.next);
        }
        for(auto& o:ops){
            bool ready=o.in->ready>=0;
            if(o.is_cpu()){
                assert(!o.active||!core[o.u]);
                if(!core[o.u]&&ready){
                    if(!o.active)begin(o);
                    pf[o.u].fd=worker[o.u].fd;
                }
                core[o.u]=true;
            }else{
                bool head=!tx[o.u]&&!rx[o.v];
                assert(!o.active||head);
                if(head&&ready){
                    if(busy_tx[o.u]||busy_rx[o.v]){
                        assert(!o.active);
                        if(!o.next){
                            T wait=max(0LL,max(bt[o.u],br[o.v])-now());
                            o.next=-1;blocked++;waiting_us+=wait;
                            assert(wait<=wire(chunk));
                        }
                    }else{
                        if(!o.active)begin(o);
                        busy_tx[o.u]=busy_rx[o.v]=true;wake=min(wake,o.next);
                    }
                }
                tx[o.u]=rx[o.v]=true;
            }
        }
        for(auto& o:bg)if(!o.active){
            assert(o.in->ready>=0);
            if(!busy_tx[o.u]&&!busy_rx[o.v]){
                busy_tx[o.u]=busy_rx[o.v]=true;begin(o);
                wake=min(wake,o.next);
            }else if(o.pos>0)interruptions++;
        }
        T us=max(0LL,min(10000LL,wake-now()));
        timespec span{us/1000000,us%1000000*1000};
        int z=ppoll(pf.data(),N,&span,nullptr);
        assert(z>=0||errno==EINTR);
        for(auto p:pf)assert(!(p.revents&(POLLERR|POLLHUP|POLLNVAL)));
    }
};
}
