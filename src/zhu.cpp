// Native paper-objective simulations and separately matched batch replay.
#include "zhu.hpp"

namespace zhu {
using Clock=chrono::steady_clock;
double micros(Clock::time_point start){
    return chrono::duration<double,micro>(Clock::now()-start).count();
}
string area(int z){return z?"hot":"uniform";}
constexpr i64 period=30*SECOND;
void shared(const Input &in,bool mixed,int rate,const string& root,ostream &out){
    string env="batch_"+area(in.z)+"_"+to_string(rate)+(mixed?"_mix":"_fixed");
    Scheduler policy(in);
    Load cpu{};
    array<Load,N> links{};
    vector<uint16_t> flags(in.q.size());
    vector<int> latency;
    i64 blocks=0,base=0,raw=0,tx=0,made=0,total=0,good=0;
    double elapsed=0;
    for(int i=0;i<5000;i+=J){
        const Job *q=&in.q[i];i64 at=q->at;
        auto start=Clock::now();
        auto p=policy.schedule(q,cpu,at,false,{},true,false);
        // One physical producer per key, one delivery per distinct destination.
        array<int,D> src{};
        array<i64,D> end{};
        array<Load,D> arrived{};
        for(auto op:p.ops){
            assert(!end[op.k] && op.end>at);
            src[op.k]=op.m;end[op.k]=op.end;
            base+=in.mc[op.k];made++;
        }
        assert(p.order.size()==J);
        for(int j:p.order){
            int d=q[j].src;raw+=q[j].mc;blocks+=q[j].n;
            auto keys=q[j].key;
            stable_sort(keys.begin(),keys.begin()+q[j].n,[&](int x,int y){return in.mc[x]>in.mc[y];});
            i64 done=at;
            for(int a=0;a<q[j].n;a++){
                int k=keys[a],v=src[k];assert(end[k]);
                auto &t=arrived[k][d];
                if(!t){
                    t=end[k];
                    if(d!=v){
                        auto &w=links[v][d];
                        w=max(t,w)+divideup(8000LL*in.kb[k],rate);
                        t=w;tx+=in.kb[k];
                    }
                }
                done=max(done,t);
            }
            assert(done>=p.done[j]);
            flags[i+j]=done<=q[j].due;good+=flags[i+j];
            total+=done-at;latency.push_back((done-at+50)/100);
        }
        elapsed+=micros(start);
    }
    sort(latency.begin(),latency.end());assert(latency.size()==5000&&raw>=base);
    ofstream f(root+"/private/"+env+"_"+to_string(in.seed)+".u16",ios::binary);
    f.write((char*)flags.data(),flags.size()*sizeof(uint16_t));f.close();assert(f);
    out<<in.seed<<","<<env<<",core_s,"<<in.hash<<",5000,"<<good<<","<<blocks
       <<","<<raw<<","<<base<<",0,0,"<<blocks-made<<",0,"<<tx<<","<<total/5e6
       <<","<<latency[4750]/10.<<","<<latency[4950]/10.<<",100,"<<elapsed/100<<"\n";
}

struct Entry{int key;i64 stamp;};
struct Config{
    const char *name;bool rg=false,merge=true,cache=true,vare=true,refresh=true;
};
struct Measures{
    i64 jobs=0,blocks=0,hits=0,merged=0,computed=0,lat=0,busy=0,refreshed=0,refreshUs=0,used=0,cap=0,scaled=0;
    double value=0,time=0;
    void write(ostream &out,int frames)const{
        assert(blocks==computed+hits+merged && jobs==J*frames && used<=cap);
        double delay=(lat/double(SECOND)-jobs)/frames,cache=N-value/frames;
        out<<","<<jobs<<","<<blocks<<","<<hits<<","<<merged<<","<<computed
           <<","<<refreshed<<","<<busy/1.e6/frames<<","<<refreshUs/1.e6/frames
           <<","<<100.*used/cap<<","<<100.*hits/blocks<<","<<lat/(jobs*1000.)
           <<","<<delay<<","<<cache<<","<<delay+cache<<","<<scaled<<","<<time/frames<<"\n";
    }
};
struct Native {
    const Input &in;
    Config opt;
    i64 ttl;
    Scheduler policy;
    RNG gains;
    Load cpu{};
    array<int,N> cap{},req{};
    array<array<int,D>,N> local{};
    array<vector<Entry>,N> cache;
    Knapsack pack;
    Native(const Input &in,Config c,int seconds):in(in),opt(c),ttl(seconds*SECOND),policy(in),gains(34510931+in.seed){
        RNG rng(2407331+in.seed);
        for(auto &x:cap)x=ui(rng,50,100)*1000;
    }
    double localH(int v,int k)const{return double(local[v][k])/max(1,req[v]);}
    double saving(int k)const{return in.kb[k]*8000.*(1./1.e10+1./1.e9);}
    i64 work(int k)const{return 100LL*in.mc[k]+336;}
    // (1)-(2): same-AP contention, simultaneous requests in this batch.
    array<i64,J> wireless(const Job *q){
        array<double,J> power{};array<double,N> sum{};array<i64,J> delay{};
        for(int j=0;j<J;j++){
            power[j]=.2*(1+9*ur(gains))*1e-9;sum[q[j].src]+=power[j];
        }
        for(int j=0;j<J;j++){
            double sinr=power[j]/(20e6*3.98e-21+sum[q[j].src]-power[j]);
            delay[j]=i64(ceil(8000/(20.e6*log2(1+sinr))*SECOND));
            assert(delay[j]>0);
        }
        return delay;
    }
    void select(int v,i64 at,const vector<Entry> &newer,double prior,Measures &m){
        auto &pool=cache[v];
        for(auto e:newer){
            auto it=find_if(pool.begin(),pool.end(),[&](auto x){return x.key==e.key;});
            if(it==pool.end())pool.push_back(e);
            else *it=e;
        }
        vector<Item> candidates;
        array<double,D> value{};
        array<i64,D> stamp{};
        int total=0;
        for(auto e:pool){
            int k=e.key;assert(!stamp[k]);stamp[k]=e.stamp;
            bool fresh=e.stamp>at;
            double age=max<i64>(0,at-e.stamp)/1.e6;
            value[k]=tanh(ttl/1.e6-age)*(fresh?prior:localH(v,k))*saving(k);
            total+=in.kb[k];candidates.push_back({k,in.kb[k],value[k]});
        }
        if(opt.vare){
            auto keys=pack.solve(candidates,cap[v]);
            pool.clear();for(int k:keys)pool.push_back({k,stamp[k]});
        }else{
            stable_sort(pool.begin(),pool.end(),[](auto a,auto b){return a.stamp<b.stamp;});
            while(total>cap[v]){total-=in.kb[pool.front().key];pool.erase(pool.begin());}
        }
        int size=0;
        bitset<D> used;
        for(auto e:pool){
            assert(!used[e.key]);used.set(e.key);
            size+=in.kb[e.key];m.value+=value[e.key];
        }
        assert(size<=cap[v]);m.used+=size;
    }
    // (18)-(19): place highest priority last in idle window, i.e. closest
    // to next release, without seeing that batch. One refresh per retained item.
    void prefetch(int v,i64 at,Measures &m){
        auto &pool=cache[v];double top=0;
        array<double,D> score{};
        for(auto e:pool){
            score[e.key]=localH(v,e.key)*ttl/1.e6*saving(e.key);
            top=max(top,score[e.key]);
        }
        for(auto e:pool){
            auto &x=score[e.key];
            x=1./((1+exp(top-x))*double(ttl-max<i64>(0,at-e.stamp)));
        }
        stable_sort(pool.begin(),pool.end(),[&](auto a,auto b){return score[a.key]>score[b.key];});
        i64 cursor=at+period;
        for(auto &e:pool){
            int k=e.key;if(cursor-work(k)<cpu[v])continue;
            assert(cursor-work(k)>=e.stamp);
            e.stamp=cursor;cursor-=work(k);m.refreshed++;m.refreshUs+=work(k);
        }
        if(cursor<at+period)cpu[v]=at+period;
    }
    Measures step(int i){
        Measures m;const Job *q=&in.q[i];i64 at=q->at;
        auto rx=wireless(q);
        auto start=Clock::now();
        bitset<D> available;
        for(int v=0;v<N;v++){
            auto &c=cache[v];m.cap+=cap[v];
            c.erase(remove_if(c.begin(),c.end(),[&](auto e){return at-e.stamp>=ttl;}),c.end());
            for(auto e:c){assert(e.stamp<=at);available.set(e.key);}
        }
        auto p=policy.schedule(q,cpu,at,true,available,opt.merge,opt.rg);
        array<vector<Entry>,N> fresh;
        for(auto op:p.ops){
            assert(!available[op.k]&&op.end>at);
            m.busy+=work(op.k);m.computed++;
            // Unfinished results may not be used for next batch's decisions.
            if(op.end<=at+period)fresh[op.m].push_back({op.k,op.end});
        }
        for(int j=0;j<J;j++){
            int v=q[j].src;req[v]++;m.jobs++;m.blocks+=q[j].n;
            for(int a=0;a<q[j].n;a++){
                int k=q[j].key[a];m.hits+=available[k];local[v][k]++;
            }
            m.lat+=p.done[j]-at+rx[j]+(opt.cache?300:200)*q[j].n;
        }
        m.merged=m.blocks-m.hits-m.computed;
        assert(m.merged>=0&&(opt.merge||m.merged==0));
        i64 prev=pack.scaled;
        if(opt.cache){
            double prior=0;int count=0;
            for(int v=0;v<N;v++)for(auto e:cache[v]){prior+=localH(v,e.key);count++;}
            if(count)prior/=count;
            else for(int v=0;v<N;v++)if(req[v]){
                prior+=accumulate(local[v].begin(),local[v].end(),0.)/req[v]/D;count++;
            }
            if(!available.any())prior/=max(1,count);
            for(int v=0;v<N;v++){
                select(v,at,fresh[v],prior,m);
                if(opt.refresh&&i+J<5000)prefetch(v,at,m);
            }
        }
        m.scaled=pack.scaled-prev;m.time=micros(start);
        return m;
    }
    void run(const string &env,ostream &out,ostream &frames){
        Measures x;
        for(int i=0;i<5000;i+=J){
            auto m=step(i);
            frames<<in.seed<<","<<env<<","<<opt.name<<","<<in.hash<<","<<i/J;
            m.write(frames,1);
            x.jobs+=m.jobs;x.blocks+=m.blocks;x.hits+=m.hits;x.merged+=m.merged;
            x.computed+=m.computed;x.lat+=m.lat;x.busy+=m.busy;x.refreshed+=m.refreshed;
            x.refreshUs+=m.refreshUs;x.used+=m.used;x.cap+=m.cap;x.value+=m.value;
            x.scaled+=m.scaled;x.time+=m.time;
        }
        out<<in.seed<<","<<env<<","<<opt.name<<","<<in.hash;
        x.write(out,100);
    }
};
void verify(){
    Knapsack test;
    auto selected=test.solve({{1,6,12.},{2,5,9.},{3,5,9.1}},10);
    sort(selected.begin(),selected.end());
    assert((selected==vector<int>{2,3})&&test.scaled==1);
    // Small exact capacity DP, separate from the scaled-value DP under test.
    RNG g(88765);
    for(int n=1;n<=40;n++)for(int t=0;t<8;t++){
        int budget=ui(g,10,55);
        vector<int> exact(budget+1);
        vector<Item> pool;
        for(int k=0;k<n;k++){
            int size=ui(g,1,10),value=ui(g,0,40);
            pool.push_back({k,size,double(value)});
            for(int b=budget;b>=size;b--)exact[b]=max(exact[b],exact[b-size]+value);
        }
        int used=0,value=0;bitset<40> seen;
        for(int k:test.solve(pool,budget)){
            assert(!seen[k]);seen.set(k);used+=pool[k].kb;value+=int(pool[k].value);
        }
        assert(used<=budget&&value<=exact.back()&&10*value>=7*exact.back());
    }
}
void experiment(int seed,string root){
    verify();
    filesystem::create_directories(root+"/private");
    string suf="_"+to_string(seed)+".csv";
    ofstream out(root+"/zhu"+suf),nat(root+"/native"+suf),frames(root+"/zframes"+suf);
    out<<setprecision(12)<<"seed,env,method,hash,n,on_time,blocks,independent_mc,base_mc,extra_mc,hits,merged,extra_n,tx_kb,mean_ms,p95_ms,p99_ms,epochs,mean_us\n";
    string first="seed,env,method,hash",tail=",n,blocks,hits,merged,computed,refreshed,cpu_seconds,refresh_seconds,used_pct,hit_pct,mean_ms,delay_cost,cache_cost,total_cost,scaled_calls,mean_us\n";
    nat<<setprecision(12)<<first<<tail;frames<<setprecision(12)<<first<<",slot"<<tail;
    const vector<Config> methods{
        {"rg_fifo",true,false,true,false,false},
        {"core_only",false,true,false,false,false},
        {"core_fifo",false,true,true,false,false},
        {"core_fifo_pre",false,true,true,false,true},
        {"core_vare",false,true,true,true,false},
        {"core_vare_pre"},
        {"no_merge",false,false,true,true,true}
    };
    for(int z:{0,2})for(bool mixed:{false,true}){
        Input in(seed,z,mixed);
        for(int rate:{10,1000})shared(in,mixed,rate,root,out);
        if(!mixed)for(int sec:{2,6,12,180})for(auto c:methods)
            Native(in,c,sec).run(area(z)+"_"+to_string(sec)+"s",nat,frames);
    }
    out.close();nat.close();frames.close();assert(out&&nat&&frames);
}
}
int main(int argc,char**argv){
    if(argc!=3)throw runtime_error("usage: zhu seed runs/Zhu");
    zhu::experiment(stoi(argv[1]),argv[2]);
}
