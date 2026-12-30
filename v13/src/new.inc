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
        if(b.good==n)break;
        Plan x=once(k,k==4?1:0);
        if(rank(x)<rank(b))b=std::move(x);
    }
    b.trials=calls;return b;
}
