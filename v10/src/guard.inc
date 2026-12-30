// Two complete plans at most. Prefer jobs with more slack per unit of
// remaining work. Penalize predicted near-misses when the counts tie.
if(mode=="guard"){
    auto o=sorted(4);
    auto slack=[&](int i){return (jobs[i].due-now-remaining[i]/cfg.n);};
    std::stable_sort(o.begin(),o.end(),[&](int a,int b){
        return remaining[a]*max(1LL,slack(b))<remaining[b]*max(1LL,slack(a));
    });
    auto risk=[&](const Plan& x){
        Time penalty=0;
        for(int i=0;i<n;i++)if(x.finish[i]<INF){
            auto margin=jobs[i].due-x.finish[i];
            penalty+=max(0LL,(jobs[i].due-now)/6-margin);
        }
        return std::make_tuple(-x.good,penalty,x.stats.elapsed,x.stats.up+x.stats.down);
    };
    Plan g=run(o,0);++calls;
    if(g.good<n||std::get<1>(risk(g))>0){
        auto alt=once(1,0);
        if(risk(alt)<risk(g))g=std::move(alt);
    }
    g.trials=calls;return g;
}
