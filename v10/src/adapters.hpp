// Stateful, per-stream forecasts. The three adapters share identical physical
// feasibility, paid masks, final delivery, rollback, and copy accounting.
namespace top9 {
using namespace std;
struct Advice {
    BEnv env{};
    he::Solution solution{};
    he::Frame sample{};
    he::Slots past{};
    he::R rate{};
    he::Hit seen{};
    he::Count pg{};
    array<array<double,50>,12> ring{};
    array<double,50> count{};
    array<double,5> look{},found{};
    array<double,50> here{};
    int slot=0,unstable=0,moves=0,proposals=0,selected=0;
    map<int,int> owner,history;
    map<int,unsigned> want;
    deque<pair<Time,int>> log;
    zhu::Knapsack knap;
    mt19937 gen;
    void init(const Config& c,int seed){
        gen.seed(920100+seed);
        env.work.fill(400);env.space.fill(3600);env.prop.fill(15000);
        for(int v=0;v<10;v++)env.mhz[v]=5000000/c.ratio[v];
    }
    template<class Storage> void targets(Storage cache){
        he::Mask x;he::Prob p;
        vector<int> keys;env.cls.clear();env.size.clear();
        array<double,5> totals{};
        for(auto h:history)totals[h.first%125/25]+=h.second;
        for(auto h:history){
            if(!h.second)continue;
            int key=h.first,cl=key%125/25,kb=0;unsigned mask=0;
            for(int v=0;v<10;v++){
                auto z=cache[v].store.find(key);
                if(z!=cache[v].store.end()){mask|=1u<<v;kb=z->second.bytes/1000;}
            }
            keys.push_back(key);x.push_back(mask);
            env.cls.push_back(cl);env.size.push_back(kb?kb:200);
            p.push_back(h.second/totals[cl]);
        }
        env.total=keys.size();
        auto stats=he::update(sample,p,x,past);
        moves+=stats.accepted;proposals+=stats.proposed;
        want.clear();
        for(int k=0;k<env.total;k++)want[keys[k]]=x[k];
    }
    template<class Storage> void prepare(const vector<Job>& jobs,Time t,const string& mode,Storage cc){
        owner.clear();
        bool hearm=mode=="he"||mode=="hecache",ama=mode=="amadeo";
        if(!hearm&&!ama)return;
        while(!log.empty()&&log.front().first<=t-24000000){
            auto it=history.find(log.front().second);
            if(!--it->second)history.erase(it);
            log.pop_front();
        }
        if(hearm){
            he::env=&env;
            while(slot<=t/2000000){
                if(slot&&slot%12==0&&mode=="hecache")targets(cc);
                if(slot){ring[(slot-1)%12]=count;count.fill(0);}
                rate={};seen={};
                for(int i=0;i<50;i++){
                    double q=1;
                    for(auto&r:ring)q+=r[i];
                    rate.r[i]=q/(2*(1+min(12,slot)));rate.sum[i/10]+=rate.r[i];
                    seen.any[i/10]=found[i/10]/max(1.,look[i/10]);
                    seen.local[i]=here[i]/max(1.,look[i/10]);
                }
                if(he::pgd(rate,seen,solution,pg)>=he::INF){++unstable;solution.y.fill(false);}
                sample[slot%12]=rate;past[slot%12]=solution;slot++;
            }
        }
        map<int,Block> distinct;map<int,Time> limit;map<int,vector<double>> dist;
        double work=0;int refs=0;
        for(auto& j:jobs)for(auto b:j.blocks){
            int k=b.key,a=k%125/25;
            log.push_back({t,k});++history[k];
            if(hearm){
                ++count[a*10+j.dst];++look[a];found[a]+=b.mask!=0;
                for(int v=0;v<10;v++)here[a*10+v]+=(b.mask>>v)&1;
            }else{
                work+=b.cpu/200.;++refs;
                if(!distinct.count(k)){distinct[k]=b;limit[k]=j.due;dist[k].resize(10);}
                limit[k]=min(limit[k],j.due);
                for(int v=0;v<10;v++)if(v!=j.dst)dist[k][v]+=b.out_bytes/1000.;
            }
        }
        if(ama){
            vector<amadeo8::Task> tasks;vector<int> key;
            for(auto&[k,b]:distinct)if(!b.mask){
                key.push_back(k);
                tasks.push_back({history[k]/clamp(t*1.e-6+.4,1.,24.),24.,b.cpu/200.,max(0.,(limit[k]-t)*1.e-6),dist[k]});
            }
            vector<double> speed(env.mhz.begin(),env.mhz.end());
            auto plan=amadeo8::native(tasks,speed,work/refs,true);
            proposals+=tasks.size();
            for(size_t i=0;i<key.size();i++)if(plan.node[i]>=0){owner[key[i]]=plan.node[i];++selected;}
        }
    }
    int route(int d,int a){
        int i=a*10+d;
        double stay=solution.lam[i]*rate.sum[a]/rate.r[i];
        if(generate_canonical<double,32>(gen)<stay)return d;
        array<double,10> w{};
        for(int v=0;v<10;v++)w[v]=max(0.,solution.lam[a*10+v]-rate.r[a*10+v]/rate.sum[a]);
        if(accumulate(w.begin(),w.end(),0.)<1e-10)return d;
        return discrete_distribution<int>(w.begin(),w.end())(gen);
    }
};
inline Advice adv;
}
