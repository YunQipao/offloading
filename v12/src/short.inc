if(mode=="lite"||mode=="one"||mode=="norisk"){
    // Admission always uses the nominal calendar. Predictions may only
    // break a tie between plans with exactly the same accepted applications.
    Plan b=once(1,0);
    auto take=[&](Plan x){
        bool same=x.good==b.good;
        for(int i=0;same&&i<n;i++)same=(x.finish[i]==INF)==(b.finish[i]==INF);
        auto risk=[&](const Plan& z){
            Time loss=0;
            for(auto& a:z.actions)if(!a.hit&&a.parent==-1){
                auto w=cfg.work(jobs[a.job].blocks[a.block],a.site);
                auto late=w*positive_delta[a.site]/1000-(jobs[a.job].due-z.finish[a.job]);
                loss+=max(0LL,late);
            }
            return loss;
        };
        bool prefer=rank(x)<rank(b);
        if(same&&mode=="lite"){
            auto i=risk(x),j=risk(b);
            if(i!=j)prefer=i<j;
        }
        if(prefer)b=std::move(x);
    };
    if(mode!="one"&&b.good<n){
        take(once(4,1));
        if(b.good<n&&b.failConflict)take(once(3,0));
    }
    b.trials=calls;return b;
}
