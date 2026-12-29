#include "amadeo8.hpp"
#ifdef NDEBUG
#error Tests require assertions
#endif
namespace {
using amadeo8::Task;
const vector<double> mu={250,500,20000};
constexpr double ell=10;

// Compare against the original constraints (8)-(9), by enumerating all
// 3^8 placements. Evaluate every assigned task with the final queue delay.
pair<double,bool> assess(const vector<Task>& tasks,const vector<int>& site){
    vector<double> load(mu.size());
    double cost=0;
    for(size_t j=0;j<tasks.size();j++){
        assert(site[j]>=0&&site[j]<int(mu.size()));
        const auto &a=tasks[j];
        double pv=a.ttl*a.rate/(1.+a.ttl*a.rate);
        double exec=(1.-pv)*a.rate;
        load[site[j]]+=exec;
        cost+=exec*a.distance[site[j]];
    }
    for(size_t j=0;j<tasks.size();j++){
        int v=site[j];
        if(mu[v]/ell<=load[v]||1./(mu[v]/ell-load[v])>tasks[j].delay)
            return {cost,false};
    }
    return {cost,true};
}
double exact(const vector<Task>& tasks){
    assert(tasks.size()==8);
    vector<int> site(tasks.size());
    double best=numeric_limits<double>::infinity();
    for(int code=0;code<6561;code++){
        int x=code;
        for(int &v:site){v=x%3;x/=3;}
        auto [cost,ok]=assess(tasks,site);
        if(ok)best=min(best,cost);
    }
    assert(isfinite(best));
    return best;
}
void native_check(){
    // Candidate revisits, including moving to a site already visited this pass.
    vector<Task> a={{14,0,10,.06,{30,10,140}}, {20,0,10,.06,{20,10,140}}};
    auto p=amadeo8::native(a,mu,ell);
    assert(p.node[0]==2&&p.node[1]==1&&p.rejected==2);
    assert(abs(a[0].cost(1)-14.)<1.e-10);
    // Strict line 21 can invalidate a previous, tighter queue bound.
    vector<Task> b={{7.,0,10,.06,{20,40,140}}, {6.,0,10,.1,{10,50,140}}};
    auto naive=amadeo8::native(b,mu,ell),safe=amadeo8::native(b,mu,ell,true);
    assert(!assess(b,naive.node).second&&assess(b,safe.node).second);
    assert(naive.node==vector<int>({0,0})&&safe.node==vector<int>({0,1}));
    // No eligible node. Must terminate, not manufacture infinite capacity.
    auto none=amadeo8::native({{25.,0,10,.04,{1}}},{250.},ell);
    assert(none.node[0]==-1&&none.rejected==1);
    auto equal=amadeo8::native({{5.,0,10,.05,{1}}},{250.},ell);
    assert(equal.node[0]==-1);
}
Job one(i64 t,int d,int key,i64 slack=SECOND){
    Job x{};x.at=t;x.due=t+slack;x.dst=d;x.n=1;x.mc=400;
    x.b[0]={key,400,200};return x;
}
void replay_check(){
    Net n;n.nodes=10;n.mbps=10;n.shared=true;
    for(int v=0;v<10;v++){n.mhz[v]=4000;n.prop[v]=10000;}
    i64 t=WARM;
    TTL=SPAN;
    Amadeo8 a(n,1,200);
    a.batch({one(t,0,0),one(t,1,0),one(t,1,0)},t,SECOND);
    assert(a.stats.queries==1&&a.stats.joins==2&&a.stats.hits==0&&a.stats.base_mc==400);
    assert(a.last_plan.size()==1&&a.last_wire.size()==1);
    assert(a.stats.fg_kb==200&&a.stats.writes_kb==0);
    assert(a.finish_us[0]==t+106250&&a.finish_us[1]==t+276250&&a.finish_us[1]==a.finish_us[2]);
    a.batch({one(t+SECOND,1,0)},t+SECOND,SECOND);
    assert(a.stats.hits==1&&a.stats.queries==2&&a.stats.writes_kb==200);
    assert(a.finish_us[3]==t+SECOND+176250);
    a.batch({one(t+TTL+106250,1,0)},t+TTL+106250,SECOND);
    assert(a.stats.hits==1&&a.stats.queries==3&&a.stats.base_mc==800);
    a.drain();
    assert(a.stats.writes_kb==400);
    Amadeo8 b(n,2,100);
    b.batch({one(t,4,2)},t,20000);
    b.batch({one(t+20000,4,2)},t+20000,20000);
    assert(b.stats.queries==2&&b.stats.joins==1&&b.stats.base_mc==400);
    b.batch({one(t+SECOND,0,3,1000)},t+SECOND,SECOND);
    b.drain();assert(!b.stats.writes_kb&&b.fallback==1&&b.rejected>=10);
    Amadeo8 c(n,3,0);c.skip_empty=true;
    Job j=one(t,0,4);j.n=2;j.mc+=400;j.b[1]={5,400,200};
    c.batch({j,j},t,SECOND);
    assert(c.stats.queries==0&&c.last_plan.size()==2&&c.finish_us[0]==t+200000);
    c.batch({j},t+SECOND,SECOND);
    assert(c.stats.queries==2&&c.stats.hits==2);c.drain();
    // Sufficient time for 19 local results, then check earliest-expiry eviction.
    Amadeo8 d(n,4,0);
    for(int k=0;k<19;k++)d.batch({one(t+k*SECOND,7,k)},t+k*SECOND,SECOND);
    d.drain();
    assert(d.stats.peak_kb==CAPACITY&&d.used[7]==3600&&!d.has(7,0)&&d.has(7,1));
    Amadeo8 e(n,5,3600);
    RNG g(1181);
    for(int slot=0;slot<500;slot++){
        i64 at=t+slot*200000LL;
        Jobs jobs;
        for(int i=0;i<22;i++)jobs.push_back(one(at,ui(g,0,9),ui(g,0,250),ui(g,1,2000000)));
        e.batch(jobs,at,200000);
    }
    e.drain();
    assert(e.stats.peak_kb<=CAPACITY&&e.assigned>0&&e.rejected>0&&e.fallback>0);
    assert(e.finish_us.size()==500*22);
    assert(e.stats.hits>0&&e.stats.joins>0&&e.stats.writes_kb<=5*10*3600);
}
void native_experiment(){
    cout<<"seed,deadline,ttl_ms,alg_cost,alg_feasible,guarded_cost,guarded_cloud,exact_cost,guarded_gap_pct\n"
        <<setprecision(14);
    for(int seed=46400;seed<46430;seed++){
        for(bool mixed:{false,true})for(int ms:{0,300,1000}){
            RNG g(seed);
            vector<Task> tasks;
            double sum=0;
            for(int j=1;j<=8;j++)sum+=pow(j,-.8);
            for(int j=1;j<=8;j++){
                double rate=100*pow(j,-.8)/sum;
                double lim=.01+.09*ur(g),ttl=-(ms*.001)*log(1.-ur(g));
                tasks.push_back({rate,ttl,ell,mixed?lim:.08,
                    {10.*ui(g,1,5),10.*ui(g,1,5),140.}});
            }
            double opt=exact(tasks);
            auto a=amadeo8::native(tasks,mu,ell),h=amadeo8::native(tasks,mu,ell,true);
            auto [cost,feasible]=assess(tasks,a.node);
            auto [guarded,valid]=assess(tasks,h.node);
            assert(valid&&guarded+1e-8>=opt&&(!feasible||cost+1e-8>=opt));
            if(!mixed)assert(feasible&&a.node==h.node);
            cout<<seed<<','<<(mixed?"mixed":"80ms")<<','<<ms<<','<<cost<<','
                <<feasible<<','<<guarded<<','<<count(h.node.begin(),h.node.end(),2)<<','
                <<opt<<','<<100*(guarded-opt)/opt<<'\n';
        }
    }
}
}
int main(){
    native_check();replay_check();native_experiment();
}
