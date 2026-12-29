#include "he7.hpp"

int main(){
    // Virtual service order follows the CPU shares, not the eventual hits.
    He7::Server queue;
    queue.push(0,{0},400/.25);queue.push(1,{1},400/.75);
    assert(queue.pop().j==1 && queue.pop().j==0 && queue.best<0);
    for(int bw:{5,100})for(int limit:{0,CAPACITY}){
        Net n;n.nodes=10;n.mbps=bw;n.shared=true;
        for(int v=0;v<10;v++){n.mhz[v]=3400+350*v;n.prop[v]=10000+1700*v;}
        He7 h(n,888,limit);
        RNG rng(567);
        for(i64 t=0;t<END;t+=SECOND/5){
            Jobs jobs;
            for(int i=0;i<2;i++){
                Job j{};j.at=t;j.dst=ui(rng,0,9);j.app=ui(rng,0,4);j.n=8;
                int a=ui(rng,0,4),start=ui(rng,0,4);
                for(int b=0;b<j.n;b++){
                    int k=a*25+(start+3*b)%25;
                    int id=ui(rng,0,9)<2?k+125*(int(t/(2*SECOND))+1):k;
                    j.b[b]={id,250+k%19*16,145+k%31*3};j.mc+=j.b[b].mc;
                }
                j.due=t+n.cpu(j.mc,j.dst)*15/10;
                jobs.push_back(j);
            }
            h.batch(jobs,t,SECOND/5);
            if(t==0)for(auto r:h.rate.r)assert(r==.5);
        }
        h.drain();
        auto &s=h.stats;
        assert(h.total_mc==s.base_mc+25*s.queries && s.writes_kb==s.bg_kb);
        assert(s.he_am>0&&s.he_steps>0&&s.queries>0&&s.hits>0&&s.hits<=s.queries);
        assert(s.offsite>0&&s.peak_kb<=CAPACITY);
        assert(h.finish_us.size()==5760 && h.complete==6240*8);
        for(auto &f:h.paid)for(int b:f)assert(!limit||b<=limit);
        for(int v=0;v<10;v++)assert(!h.busy(v));
        cout<<"He "<<bw<<" "<<limit<<" am="<<s.he_am<<" moves="<<s.he_moves
            <<" steps="<<s.he_steps<<" unstable="<<s.he_unstable
            <<" hits="<<s.hits<<" paid="<<s.queries<<" offsite="<<s.offsite
            <<" bg="<<s.bg_kb<<" total_mc="<<h.total_mc<<endl;
    }
}
