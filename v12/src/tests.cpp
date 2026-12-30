#define main archived_benchmark
#include "bench.cpp"
#undef main
int main(){
    // Distinct destinations, one repeated. Both costs prefer node 0,
    // the higher cost wins the contested slot. Eq. (9) is strict.
    using amadeo8::Task;
    Task a{1,0,1,0.8,{1,3}},b{1,0,1,0.8,{2,4}};
    auto p=amadeo8::native({a,b},{2.5,3.5},1);
    assert(p.node[1]==0&&p.node[0]==1);
    a.delay=1.;a.distance.resize(1);assert(amadeo8::native({a},{2},1).node[0]==-1);
    a.rate=2;a.ttl=2;
    assert(abs(a.demand()-.4)<1e-12);
    // Backtracking, simplex constraints and the mode switch.
    BEnv e;e.work.fill(400);e.mhz.fill(5000);e.space.fill(3600);e.prop.fill(15000);
    he::env=&e;he::ws=5;he::R r;r.r.fill(.6);r.sum.fill(6);
    he::Count cnt;he::Solution sol;he::Hit h;
    for(double hit:{0.,.9}){
        h.any.fill(hit);h.local.fill(hit);
        assert(he::pgd(r,h,sol,cnt)<he::INF);
        for(int i=0;i<5;i++){
            double t=0;
            for(int v=0;v<10;v++){t+=sol.lam[i*10+v];assert(sol.y[i*10+v]==(hit>0));}
            assert(abs(t-1)<1e-7);
        }
        for(int v=0;v<10;v++){
            double t=0;for(int i=0;i<5;i++)t+=sol.f[i*10+v];
            assert(abs(t-1)<1e-7);
        }
    }
    assert(cnt.solved==2&&cnt.gain>=0);
    // Enumerate all subsets of small VaRe-C instances as a diagnostic.
    mt19937 gen(53503);zhu::Knapsack dp;double worst=1;int exact=0;
    for(int t=0;t<256;t++){
        vector<zhu::Item> items;
        for(int i=0;i<9;i++)items.push_back({i,int(gen()%9)+1,double(gen()%80+1)});
        double best=0;
        for(int m=0;m<(1<<9);m++){
            int size=0;double val=0;for(auto x:items)if(m>>x.id&1){size+=x.kb;val+=x.value;}
            if(size<=16)best=max(best,val);
        }
        double chosen=0;int size=0;set<int> ids;
        for(int i:dp.solve(items,16)){assert(ids.insert(i).second);chosen+=items[i].value;size+=items[i].kb;}
        assert(size<=16&&chosen<=best);worst=min(worst,chosen/best);exact+=chosen==best;
    }
    cout<<"knapsack exact/256 "<<exact<<" min ratio "<<worst<<"\n";
    Input in(53504,10,-4,60,50,0,2);
    Runner runner(in,"zhucache_native");
    // The first virtual completion score picks the shorter job.
    // Two consumers share one 200-MC calculation and one paid snapshot.
    vector<Job> q{{0,5000000,{{2,40000,0,100,0},{1,120000,0,100,0}}},{1,5000000,{{2,40000,0,100,0}}}};
    F.snapshot={{1,0},{2,0}};
    auto z=Planner(q,runner.c,runner.s,0,false,"zhucache").solve();
    assert(z.actions[0].job==1&&z.stats.joins==1&&F.charged==2000&&z.stats.base==160000);
    for(int t=0;t<500;t++){
        F=Flags{};
        vector<Job> jobs=in.batches[(t%12)*5];
        for(auto& j:jobs)j.due=100000+gen()%900000;
        auto solve=[&](string mode){return Planner(jobs,runner.c,runner.s,0,true,mode).solve();};
        auto first=solve("one");
        for(auto& delta:positive_delta)delta=gen()%1801;
        auto l=solve("lite");
        assert(l.good>=first.good&&l.trials<=3&&l.stats.extra*5<=l.state.budget);
        if(first.good==20)assert(l.trials==1);
    }
    cout<<"500 admission checks and adapter fixtures passed\n";
    return 0;
}
