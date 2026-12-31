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
if(mode=="swift"||mode=="upward"||mode=="core"){
    if(mode=="upward"||mode=="core"){
        auto o=sorted(0);
        auto score=[&](int i){
            Time peak=0;
            if(mode=="upward"){
                for(auto b:jobs[i].blocks){
                    Time w=0;
                    for(int v=0;v<cfg.n;v++)w+=cfg.work(b,v)+(v==jobs[i].dst?0:cfg.prop+cfg.wire(b.out_bytes));
                    peak=max(peak,w);
                }
                return -peak;
            }
            vector<Time> t(cfg.n);for(int v=0;v<cfg.n;v++)t[v]=original.res[3*v].tail(now);
            auto blocks=jobs[i].blocks;
            std::sort(blocks.begin(),blocks.end(),[](auto x,auto y){return x.cpu>y.cpu;});
            for(auto b:blocks){
                int v=std::min_element(t.begin(),t.end())-t.begin();
                t[v]+=cfg.work(b,v);peak=max(peak,t[v]);
            }
            return peak;
        };
        vector<Time> scores(n);for(int i:o)scores[i]=score(i);
        std::stable_sort(o.begin(),o.end(),[&](int i,int j){return scores[i]<scores[j];});
        auto b=run(o,0);b.trials=1;return b;
    }
    Plan b=once(1,0);
    for(int k:{3,0,2,4}){
        if((b.good==n&&F.option!="full")||F.option=="first")break;
        Plan x=once(k,k==4?1:0);
        if(rank(x)<rank(b))b=std::move(x);
    }
    b.trials=calls;return b;
}
