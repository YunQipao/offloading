// Conditional exact benchmark. Share the actual executor, enumerate every
// per-key static placement, and separately include the dynamic first trigger.
#include "choice8.hpp"
#ifdef NDEBUG
#error "Build this check with assertions enabled"
#endif

namespace {
constexpr int sites=10, keys=3, radix=sites+1, plans=radix*radix*radix;
using Machine=Online<sites>;
using Snapshot=State<sites>;

struct Instance {
    Net net;
    Snapshot initial;
    Jobs jobs;
    i64 demand=0;
    int refs=0;
    explicit Instance(int seed) {
        RNG g(17090123+seed);
        net.nodes=sites;net.B=true;net.shared=true;
        net.mbps=array<int,4>{5,10,25,100}[seed%4];
        // Identical background reservations for all methods in this instance.
        for(int v=0;v<sites;v++){
            net.mhz[v]=ui(g,3000,7500);
            net.prop[v]=ui(g,10000,30000);
            initial.cpu[v]=ui(g,0,80000);
            for(int w=0;w<sites;w++)if(v==w)initial.wire[v][w]=ui(g,0,150000);
        }
        array<Block,keys> b{};
        for(int k=0;k<keys;k++)b[k]={k,ui(g,200,600),ui(g,140,260)};
        int n=ui(g,6,10);
        for(int j=0;j<n;j++){
            Job q{};q.dst=ui(g,0,sites-1);q.app=ui(g,0,4);
            // Include every key, use a random permutation without replacement
            // after the forced first block of the first three requests.
            q.n=ui(g,1,2);
            int a=j<keys?j:ui(g,0,keys-1);
            q.b[0]=b[a];
            if(q.n==2)q.b[1]=b[(a+ui(g,1,keys-1))%keys];
            for(int z=0;z<q.n;z++)q.mc+=q.b[z].mc;
            int scale=11+4*ui(g,0,2);
            q.due=net.cpu(q.mc,q.dst)*scale/10;
            jobs.push_back(q);demand+=q.mc;refs+=q.n;
        }
    }

    void verify(const Result&r,const Snapshot &s)const{
        const auto&c=r.score;
        assert(s.budget==demand && s.used==c.extra && 5*s.used<=s.budget);
        assert(c.look==0 && c.hits==0 && c.base+c.exposed+c.extra==demand);
        assert(s.live.size()==keys && r.finish.size()==jobs.size());
        i64 count=0,sum=0,opens=0,extra=0;
        for(size_t j=0;j<jobs.size();j++){
            assert(r.finish[j]>0);
            count+=r.finish[j]<=jobs[j].due;sum+=r.finish[j];
        }
        assert(count==c.on && sum==c.lat);
        for(int v=0;v<sites;v++){
            assert(s.cpu[v]>=initial.cpu[v]);
            for(int d=0;d<sites;d++)assert(s.wire[v][d]>=initial.wire[v][d]);
        }
        for(const auto &x:s.live){
            assert(x.root.node>=0 && x.root.end<=s.cpu[x.root.node]);
            if(x.copy.node<0)continue;
            int v=x.copy.node;
            assert(v!=x.root.node && x.copy.start>=initial.cpu[v] && x.copy.end<=s.cpu[v]);
            opens++;
            // The first three jobs' first blocks deliberately index the keys.
            const auto &b=jobs[x.key].b[0];
            assert(b.key==x.key && x.copy.end-x.copy.start==net.cpu(b.mc,v));
            extra+=b.mc;
        }
        assert(opens==c.opens && extra==c.extra);
    }

    Result online(int search)const{
        auto cfg=make8(search==0?"none":search==3?"greedy":"eco");
        Machine m(net,cfg);
        m.st=initial;m.p.cache=false;
        auto q=jobs;
        auto r=m.run(q,0,10*SECOND,true);
        verify(r,m.st);
        return r;
    }
    Order fixedOrder(int mode)const{
        // Recover the exact no-copy winner. placement() returns its own
        // Result and need not preserve the selected mode in that Result.
        assert(mode>=0 && mode<=3);
        Order order(jobs.size());iota(order.begin(),order.end(),0);
        auto priority=[&](int j)->i64{
            const auto &x=jobs[j];
            if(mode==1)return x.due;
            if(mode==2)return x.mc;
            return x.due-net.cpu(x.mc,x.dst);
        };
        if(mode!=0)sort(order.begin(),order.end(),[&](int i,int j){
            return make_pair(priority(i),i)<make_pair(priority(j),j);
        });
        return order;
    }
    void solve(int seed)const{
        const auto wait=online(0),first=online(3),group=online(2);
        const int mode=wait.selected;
        const auto order=fixedOrder(mode);
        Machine m(net,{"enumerate",0,2,false});
        m.p.cache=false;m.capture=false;
        Result r(jobs.size());
        Snapshot state;
        auto replay=[&](bool fixed){
            state=initial;state.budget=demand;
            m.proposing=fixed;
            m.schedule(state,jobs,order,mode,2,0,r,nullptr);
            verify(r,state);
        };
        // First-trigger may bypass an earlier reference and open at a later
        // reference. Its behavior is not necessarily a fixed-site plan.
        replay(false);
        auto rawFirst=r.score;
        const auto &accepted=rawFirst.on>wait.score.on?r:wait;
        assert(first.finish==accepted.finish && first.score.rank()==accepted.score.rank());
        Costs best=wait.score;
        int bestPlan=0,improving=0;
        bool foundGroup=false;
        for(int plan=0;plan<plans;plan++){
            int code=plan;
            m.site.clear();
            for(int k=0;k<keys;k++,code/=radix){
                int digit=code%radix;
                if(digit)m.site[k]=digit-1;
            }
            replay(true);
            if(!plan)assert(r.finish==wait.finish && r.score.rank()==wait.score.rank());
            if(r.finish==group.finish && r.score.rank()==group.score.rank())foundGroup=true;
            improving+=r.score.on>wait.score.on;
            if(m.better(r.score,best)){best=r.score;bestPlan=plan;}
        }
        assert(foundGroup || (group.finish==first.finish && group.score.rank()==first.score.rank()));
        auto optimum=best;
        if(m.better(first.score,best)){optimum=first.score;bestPlan=-1;}
        assert(wait.score.on<=first.score.on && first.score.on<=group.score.on);
        assert(group.score.on<=optimum.on && optimum.on<=i64(jobs.size()));
        assert(!group.score.extra || group.score.on>wait.score.on);
        assert(!first.score.extra || first.score.on>wait.score.on);
        cout<<seed<<','<<net.mbps<<','<<jobs.size()<<','<<refs<<','<<mode<<','<<plans
            <<','<<wait.score.on<<','<<first.score.on<<','<<group.score.on<<','<<best.on
            <<','<<optimum.on<<','<<demand<<','<<first.score.extra<<','<<group.score.extra
            <<','<<optimum.extra<<','<<bestPlan<<','<<improving<<','<<rawFirst.on
            <<','<<group.tries<<','<<foundGroup<<'\n';
    }
};
}

int main(){
    cout<<"seed,mbps,n,blocks,mode,plans,wait_on,first_on,group_on,static_on,best_on,"
          "independent_mc,first_extra_mc,group_extra_mc,best_extra_mc,best_plan,"
          "improving_plans,raw_first_on,group_tries,group_static\n";
    for(int seed=18200;seed<20200;seed++)Instance(seed).solve(seed);
    assert(cout.good());
}
