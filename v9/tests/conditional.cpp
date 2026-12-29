// Conditional oracle for ONE admission event. Independent route enumeration,
// shared insertion calendars. No solver tolerance or search timeout.
#include "policy.hpp"
#include <random>
#include <iostream>
#include <set>
#include <functional>
using namespace top9;
using namespace std;
struct Oracle {
    const vector<Job>& q;
    const Config& c;
    int target=0,visited=0,n=4;
    unsigned complete=0;
    void dfs(const State& s,int orderMask,int admitted){
        target=max(target,admitted);
        if(target==n)return;
        for(int i=0;i<n;i++)if(!(orderMask&(1<<i))){
            for(int first=0;first<=1;first++){
                State x=s;
                auto&j=q[i];
                auto attempt=[&](State& a,int k,int v){
                    ++visited;
                    auto b=j.blocks[k];int d=j.dst;
                    auto& z=a.live[b.key];
                    Time t=0;
                    for(int r=0;r<z.count;r++)if(z.root[r].node==v)t=z.root[r].ready;
                    auto send=[&](int u,int w,int bytes){
                        if(u==w||!bytes)return;
                        Time len=c.wire(bytes),h=a.pair_gap(u,w,t,len,c);
                        a.res[3*u+2].add(h,len);a.res[3*w+1].add(h,len);t=h+len+c.prop;
                    };
                    if(!t){
                        if(z.count==1){
                            if((a.used+b.cpu)*5>a.budget)return false;
                            a.used+=b.cpu;
                        }
                        assert(z.count<2);
                        send(d,v,b.in_bytes);
                        Time w=c.work(b,v),start=a.res[3*v].gap(t,w);
                        a.res[3*v].add(start,w);t=start+w;
                        z.root[z.count++]={v,0,t};
                    }
                    send(v,d,b.out_bytes);
                    return t<=j.due;
                };
                for(int v=0;v<2;v++){
                    State y=x;
                    if(!attempt(y,first,v))continue;
                    for(int w=0;w<2;w++){
                        State z=y;
                        if(!attempt(z,1-first,w))continue;
                        if(!admitted)complete|=1u<<i;
                        dfs(z,orderMask|(1<<i),admitted+1);
                        if(target==n)return;
                    }
                }
            }
        }
    }
};
int main(){
    cout<<"seed,bw,shared,n,certified,visited,best,edf,direct,group,adaptive,joint,pair,rich\n";
    for(int seed=37000;seed<39000;seed++){
        std::mt19937 g(seed);
        int shared=(seed/4)%2;
        Config c;c.n=2;c.mbps=std::array<int,4>{5,10,25,100}[seed%4];c.prop=15000;
        State s(2);
        for(int v=0;v<2;v++){
            c.ratio[v]=800+g()%401;
            for(int r=0;r<3;r++)s.res[3*v+r].add(0,g()%50000);
        }
        vector<Job> j(4);int id=0;
        vector<Block> desc;
        for(int k=0;k<8;k++)desc.push_back({k,Time((200+g()%401)*200),50000,1000*int(140+g()%121),0});
        for(auto&x:j){
            x.dst=g()%2;Time total=0;
            for(int k=0;k<2;k++){
                int ix=shared?2*(g()%2)+k:id++;
                auto b=desc[ix];x.blocks.push_back(b);total+=c.work(b,x.dst);s.budget+=b.cpu;
            }
            x.due=total*(11+4*(g()%3))/10;
        }
        Oracle u{j,c};u.dfs(s,0,0);
        // The empty plan and every ordered proper subset are allowed. A full
        // solution reaches the global count bound and ends the search.
        int cert=0;Time budget=s.budget;s.budget=0;
        Planner p(j,c,s,0,true,"direct");
        assert(p.original.budget==budget);
        for(int i=0;i<4;i++)if(p.impossible(p.original,i)){
            ++cert;assert(!(u.complete&(1u<<i))&&u.target<4);
        }
        cout<<seed<<','<<c.mbps<<','<<shared<<",4,"<<cert<<','<<u.visited<<','<<u.target;
        int ref=0;
        for(string m:{"edf","direct","group","adaptive","joint","pair","rich"}){
            Plan v=Planner(j,c,s,0,true,m).solve();
            if(m=="direct")ref=v.good;
            if(m=="group"||m=="adaptive"||m=="joint")assert(v.good>=ref);
            assert(v.good<=u.target);
            cout<<','<<v.good;
        }
        cout<<'\n';
    }
}
