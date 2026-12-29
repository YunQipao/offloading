#pragma once
// After lookup, before dispatch. No request not yet released is an input.
namespace gate {
struct Work {
    int n=0;
    i64 cpu[10]{},wire[10]{};
    i64 total_cpu=0,total_wire=0;
    void add(i64 c,i64 w){
        assert(c>0&&w>0&&n<10);
        total_cpu+=cpu[n]=c;
        total_wire+=wire[n++]=w;
    }
    bool fits(i64 c,i64 w,int i=0)const{
        // Binary partition. Capacities already truncated at zero.
        if(i==n)return true;
        return (cpu[i]<=c&&fits(c-cpu[i],w,i+1))
            || (wire[i]<=w&&fits(c,w-wire[i],i+1));
    }
};
inline bool impossible(const Job& j,i64 t,const Net& net,State<N8>& s){
    assert(net.shared&&net.B&&j.at<=t);
    if(t>j.due)return true;
    int d=j.dst;
    i64 c=max(0LL,j.due-max(t,s.cpu[d]));
    i64 w=max(0LL,j.due-net.prop[d]-max(t,s.wire[d][d]));
    Work q;
    for(int i=0;i<j.n;i++){
        auto& b=j.b[i];
        if(b.cached&(1u<<d))continue;                     // paid local hit
        const auto* live=s.get(b.key,false);
        if(live&&live->root.end>t)continue;             // free any pending key
        for(int k=0;k<i;k++)assert(j.b[k].key!=b.key); // workload invariant
        i64 x=net.cpu(b.mc,d),y=net.wire(b.kb);
        if(x>c&&y>w)return true;
        q.add(x,y);
    }
    return c<q.total_cpu&&w<q.total_wire&&!q.fits(c,w);
}
}
