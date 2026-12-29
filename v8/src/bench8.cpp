#include "common.hpp"
#include "engine8.hpp"
#include "choice8.hpp"
#if N8==10
#include "amadeo8.hpp"
#if __has_include("dgma8.hpp")
#include "dgma8.hpp"
#define HAVE_DG
#endif
#include "he7.hpp"
#include "zhu7.hpp"
#endif
#include <filesystem>
#include <sstream>
#ifdef NDEBUG
#error Keep assertions enabled
#endif

// Only this driver has access to a complete trace. Each arm receives one
// already released batch, including empty ticks; the input hash excludes bw.
struct Experiment {
    int seed,cap;
    i64 repeats=0,windows=0,refs=0;
    vector<i64> decisions;
    i64 trials=0, search=0, offers=0, accepts=0, assigned=0, fallback=0, feeds=0;
    double peakCpu=0,peakLink=0;
    int cpuRate,share,loadPct,tierAdjust,factor,lag;
    vector<i64> measured;
    int fixedBlocks;
    i64 plan=0,admission=0,refresh=0,p99plan=0;
    i64 memory() const{
        rusage r{};getrusage(RUSAGE_SELF,&r);return r.ru_maxrss;
    }
    void reset(){
        trials=search=offers=accepts=assigned=fallback=feeds=0;
        plan=admission=refresh=p99plan=0;peakCpu=peakLink=0;decisions.clear();
    }
    Net net;
    i64 step;
    vector<Jobs> groups;
    vector<i64> at,due;
    i64 requests=0,blocks=0,ind=0;
    u64 hash=1469598103934665603ULL;
    vector<uint32_t> flags;
    string env,root;
    ofstream out;
    Experiment(int s,int bw,int cap,string load,string root,int cpuRate,int share,int loadPct,int tierAdjust,int factor,int lag,int fixedBlocks):
        seed(s),cap(cap),cpuRate(cpuRate),share(share),loadPct(loadPct),tierAdjust(tierAdjust),factor(factor),lag(lag),fixedBlocks(fixedBlocks),root(root){
        env=load+"_"+to_string(bw)+"_"+to_string(cap);
        generate(load,bw);
        flags.resize(at.size());
        out.open(root+"/scores_"+env+"_"+to_string(seed)+".csv");
        out<<setprecision(15)<<"seed,env,method,hash,n,on_time,mean_ms,p95_ms,p99_ms,requests,blocks,ind_mc,base_mc,extra_mc,pre_mc,queries,lookup_mc,hits,joins,fg_kb,bg_kb,fg_us,bg_us,writes_kb,peak_kb,peak_us,direct_us,he_am,he_steps,he_moves,he_unstable,pre_count,dp_calls,dp_scaled,offsite,us_job,decisions,dec50_us,dec95_us,dec99_us,decmax_us,decmean_us,decision_late,tests,extra_trials,offers,accepted,assigned,fallback,repeat_pct,same_window_pct,tail_growth_ms,drain_ms,peak_cpu_ms,peak_link_ms,replayed_us,rss_kib,plan_us_job,admit_us_job,refresh_us_job,plan99_us,flag_check\n";
    }
    void generate(const string &load,int bw){
        RNG g(201166+seed),qgen(1899+seed),probes(982141+seed),shift(996633+seed),arrivals(914123+seed);
        net.B=true;net.nodes=N8;net.mbps=bw;net.shared=true;
        for(int v=0;v<N8;v++){
            net.mhz[v]=ui(g,3000,7500);net.prop[v]=ui(g,10000,30000);
            mix(hash,net.mhz[v]);mix(hash,net.prop[v]);
        }
        const bool batch=load=="batch",single=load=="single";
        assert(batch||single||load=="light"||load=="stream"||load=="burst"||load=="dense");
        int pieces=batch?1:10;step=2*SECOND/pieces;
        groups.resize(END/step);
        constexpr int K=125;
        int mc[K],kb[K],rank[K];
        for(int k=0;k<K;k++){mc[k]=ui(g,200,600);kb[k]=ui(g,140,260);rank[k]=k;}
        RNG versions(173827+seed);
        set<int> prior;
        int unique=1000000;
        for(int h=-2;h<24;h++){
            for(int cluster=0;cluster<5;cluster++)for(int i=0;i<((h==8||h==16)?6:1);i++){
                int j=25*cluster;swap(rank[j+ui(shift,0,4)],rank[j+ui(shift,5,24)]);
            }
            int p=!batch&&!single&&h>=8&&h<16?20:80;
            for(int w=0;w<12;w++){
                int index=(h+2)*12+w;
                int size=single?160:load=="light"?5:20;
                if(load=="burst")size=w==0?74:11;
                if(load=="dense")size=w<6?43:6;
                size=max(1,int(round(size*loadPct/100.)));
                set<int> win;
                for(int j=0;j<size;j++){
                    int part=ui(arrivals,0,pieces-1);
                    Job x{};x.at=index*2*SECOND+part*step;
                    int cls=ui(qgen,0,4);x.app=ui(qgen,0,4);x.dst=cls+x.app;
                    if(N8!=10)x.dst=(cls*5+x.app)%N8;
                    x.n=single?1:ui(qgen,6,10);if(fixedBlocks)x.n=fixedBlocks;array<bool,25> taken{};
                    for(int z=0;z<x.n;z++){
                        int pos;
                        do{pos=min(24,int(pow(26.,ur(qgen)))-1);}while(taken[pos]);
                        taken[pos]=true;
                        int k=rank[cls*25+pos];
                        int key=ui(qgen,1,100)<=p?k:(index+1)*K+k;
                        // Independent version RNG preserves task size, cycle demand and deadlines.
                        if(share>=0){
                            int draw=ui(versions,1,100);
                            key=draw<=share? k : unique++;
                            if(share==101)key=(index+1)*K+k;
                            if(share==102)key=(index%12+1)*K+k;
                        }
                        if(x.at>=WARM){refs++;repeats+=prior.count(key);windows+=win.count(key);}
                        prior.insert(key);win.insert(key);
                        x.b[z]={key,mc[k],kb[k],0,ur(probes)<.025};x.mc+=mc[k];
                    }
                    int tier=ui(qgen,0,2);
                    x.due=x.at+net.cpu(x.mc,x.dst)*(11+4*tier+tierAdjust)/10;
                    groups.at(index*pieces+part).push_back(x);
                }
            }
        }
        for(int v=0;v<N8;v++)net.mhz[v]=net.mhz[v]*cpuRate/100;
        net.factor=factor;
        for(auto &q:groups)for(auto&j:q){
            requests++;blocks+=j.n;ind+=j.mc;
            mix(hash,j.at);mix(hash,j.due);mix(hash,j.dst);mix(hash,j.app);mix(hash,j.n);
            for(int i=0;i<j.n;i++){
                auto &b=j.b[i];
                mix(hash,b.key+2);mix(hash,b.mc);mix(hash,b.kb);mix(hash,b.probe);
                assert(!b.cached);
            }
            if(j.at>=WARM){at.push_back(j.at);due.push_back(j.due);}
        }
    }
    void paper(Common &a){
        assert(a.total_mc==a.stats.base_mc+a.stats.pre_mc+25*a.stats.queries);
        for(int v=0;v<N8;v++){
            assert(!a.busy(v));peakCpu=max(peakCpu,double(a.cpu[v]-END));
            peakLink=max(peakLink,double(a.lane[v]-END));
        }
    }
    void logrow(int bit,string name,Metrics m,const vector<i64>& finish,double micros){
        int n=int(at.size());assert(n==int(finish.size())&&n>0);
        i64 total=0,good=0,early=0,late=0,ne=0,nl=0,drain=0;
        u64 flagHash=197;
        for(int i=0;i<n;i++){
            mix(flagHash,finish[i]<=due[i]);
            if(at[i]<WARM+4*SPAN){early+=finish[i]-at[i];ne++;}
            if(at[i]>=END-4*SPAN){late+=finish[i]-at[i];nl++;}
            drain=max(drain,finish[i]-END);
        }
        auto sorted=decisions;sort(sorted.begin(),sorted.end());
        auto percentile=[&](int p){return sorted.empty()?0.:sorted[sorted.size()*p/100]/1000.;};
        double avg=accumulate(sorted.begin(),sorted.end(),0.)/max(size_t(1),sorted.size())/1000.;
        int exceeded=count_if(sorted.begin(),sorted.end(),[&](i64 t){return t>1000*step;});
        vector<i64> latency;
        for(int i=0;i<n;i++){
            assert(finish[i]>=at[i]);i64 dt=finish[i]-at[i];
            total+=dt;latency.push_back(dt);
            if(finish[i]<=due[i]){good++;flags[i]|=1u<<bit;}
        }
        sort(latency.begin(),latency.end());
        assert(5*(m.pre_mc+m.extra_mc)<=ind&&m.base_mc+m.extra_mc<=ind);
        assert(m.peak_kb<=CAPACITY&&m.peak_us<=net.wire(QUANTUM));
        assert(m.queries<=blocks&&m.queries>=m.hits&&m.hits+m.joins<=blocks);
        assert(!cap||m.writes_kb<=cap*26LL*N8);
        out<<seed<<","<<env<<","<<name<<","<<hash<<","<<n<<","<<good<<","<<total/(1000.*n)<<","<<latency[n*95/100]/1000.<<","<<latency[n*99/100]/1000.<<","<<requests<<","<<blocks<<","<<ind<<","<<m.base_mc<<","<<m.extra_mc<<","<<m.pre_mc<<","<<m.queries<<","<<25*m.queries<<","<<m.hits<<","<<m.joins<<","<<m.fg_kb<<","<<m.bg_kb<<","<<m.fg_us<<","<<m.bg_us<<","<<m.writes_kb<<","<<m.peak_kb<<","<<m.peak_us<<","<<m.direct_us<<","<<m.he_am<<","<<m.he_steps<<","<<m.he_moves<<","<<m.he_unstable<<","<<m.pre_count<<","<<m.dp_calls<<","<<m.dp_scaled<<","<<m.offsite<<","<<micros/requests<<","<<sorted.size()<<","<<percentile(50)<<","<<percentile(95)<<","<<percentile(99)<<","<<(sorted.empty()?0.:sorted.back()/1000.)<<","<<avg<<","<<exceeded<<","<<trials<<","<<search<<","<<offers<<","<<accepts<<","<<assigned<<","<<fallback<<","<<100.*repeats/refs<<","<<100.*windows/refs<<","<<(double(late)/nl-double(early)/ne)/1000.<<","<<drain/1000.<<","<<peakCpu/1000.<<","<<peakLink/1000.<<","<<feeds<<","<<memory()<<","<<plan/1000./requests<<","<<admission/1000./requests<<","<<refresh/1000./requests<<","<<p99plan/1000.<<","<<flagHash<<"\n";
        out.flush();assert(out);
    }
    template<class Controller>
    void baseline(int bit,string name,Controller& a,Clock::time_point start){
        i64 t=0;
        for(const auto &q:groups){
            auto startBatch=Clock::now();
            a.batch(q,t,step);
            if(!q.empty())decisions.push_back(elapsed_ns(startBatch));
            t+=step;
        }
#if N8==10
        if constexpr(is_same_v<Controller,Amadeo8>){assigned=a.assigned;fallback=a.fallback;}
#endif
        a.drain();double us=elapsed_ns(start)/1000.;
        paper(a);logrow(bit,name,a.stats,a.finish_us,us);
    }
    void run(int bit,string name){
        reset();
        auto start=Clock::now();
#if N8==10
#ifdef HAVE_DG
        if(name=="dgma"||name=="dgplus"){
            DGMA8 a(net,seed,cap);a.raw=name=="dgma";baseline(bit,name,a,start);return;
        }
#endif
        assert(name!="dgma"&&name!="dgplus");
        if(name=="amadeo"){Amadeo8 a(net,seed,cap);baseline(bit,name,a,start);return;}
        if(name=="local"){
            Common c(net,seed,cap);
            for(const auto&q:groups)for(const auto&j:q){
                c.stats.base_mc+=j.mc;
                c.record(j,c.compute(j.dst,j.at,j.mc));
            }
            logrow(bit,name,c.stats,c.finish_us,elapsed_ns(start)/1000.);return;
        }
        if(name=="he"||name=="he_direct"){He7 a(net,seed,cap);a.direct_return=name=="he_direct";baseline(bit,name,a,start);return;}
        if(name=="zhu"||name=="zhu_nopre"||name=="zhu_early"){Zhu7 a(net,seed,cap,name!="zhu_nopre");a.eager=name=="zhu_early";baseline(bit,name,a,start);return;}
        #endif
        bool disable=name=="merge"||name=="off";
        auto config=make8(name);
        string cache=disable?"off":(name=="fast"||name=="eco_fast"?"fast":"dual");
        seven::Choice choice{name=="fast"?"pace":name,cache};
        net.strict=name=="strict";
        Online<N8> w(net,config);
        seven::Engine e(w,choice,cap);e.step_hint=step;
        Metrics m;
        vector<i64> finish(requests,-1);
        auto emit=[&](const Jobs &q,const Result&r,const Monitor&a,const vector<size_t>&ids){
            trials+=r.tries;offers+=a.offers;accepts+=a.accepted;
            auto&c=r.score;
            assert(c.look==25*a.queries);
            m.queries+=a.queries;m.hits+=c.hits;m.joins+=c.joins;
            m.base_mc+=c.base;m.extra_mc+=c.extra;
            for(size_t i=0;i<q.size();i++){
                assert(finish.at(ids[i])<0&&r.finish[i]>=q[i].at);
                finish[ids[i]]=r.finish[i];
            }
        };
        i64 t=0;size_t cursor=0;
        i64 busy=0;
        size_t ix=0;
        for(const auto&q:groups){
            i64 release=t;
            if(!q.empty() && !measured.empty()){
                i64 delay=divideup(measured.at(ix++)*lag,1000);
                busy=max(t,busy)+delay;
                release=busy;feeds+=release-t;
            }
            auto begin=Clock::now();
            if(!q.empty())assert(release>=e.clock);
            e.advance(max(e.clock,release),step,emit);
            if(!q.empty()){
                e.submit(q,release,true,cursor);cursor+=q.size();
                e.advance(release+40000,step,emit);
                decisions.push_back(elapsed_ns(begin));
            }
            t+=step;
        }
        trials+=e.preview_tests;search=w.tried;
        e.advance(1LL<<55,step,emit);
        assert(cursor==finish.size()&&*min_element(finish.begin(),finish.end())>=0);
        auto &s=w.st;
        assert(s.budget==ind&&5*s.used<=s.budget);
        m.fg_kb=s.all_tx;m.direct_us=s.direct_hold;m.peak_us=s.peak_block;
        for(int v=0;v<N8;v++){
            auto &p=e.channel[v];auto &c=e.stores[v];
            peakCpu=max(peakCpu,double(s.cpu[v]-END));
            peakLink=max(peakLink,double(e.lane(v)-END));
            assert(p.bytes==p.issued&&p.bytes==p.delivered&&p.slow<=p.bytes);
            assert(e.lane(v)>=p.work+s.busy_us[v]&&p.pending.empty()&&p.installing.empty());
            m.writes_kb+=c.total_written;m.peak_kb=max(m.peak_kb,c.peak);
            m.fg_us+=s.busy_us[v];m.bg_us+=p.work;m.bg_kb+=p.bytes;
            assert(!cap||c.total_written-p.slow+p.bytes<=26LL*cap);
        }
        double us=elapsed_ns(start)/1000.;
        plan=e.planNs;admission=e.admitNs;refresh=e.refreshNs;
        auto &pt=e.planTimes;sort(pt.begin(),pt.end());p99plan=pt.at(pt.size()*99/100);
        assert(net.factor*s.used<=ind);
        finish.erase(finish.begin(),finish.begin()+requests-at.size());
        logrow(bit,name,m,finish,us);
    }
    void save(){
        ofstream f(root+"/private/"+env+"_"+to_string(seed)+".u32",ios::binary);
        f.write((const char*)flags.data(),flags.size()*sizeof(uint32_t));f.close();
        out.close();assert(out&&f);
    }
};
int main(int argc,char**argv){
    assert(argc>=15&&argc<=46);
    string dest=argv[1];
    int seed=stoi(argv[2]),bw=stoi(argv[4]),cap=stoi(argv[5]);
    assert(!cap||cap>=288);
    TTL=stoll(argv[6])*SECOND;
    filesystem::create_directories(dest+"/private");
    Experiment run(seed,bw,cap,argv[3],dest,stoi(argv[7]),stoi(argv[8]),stoi(argv[9]),
                   stoi(argv[10]),stoi(argv[11]),stoi(argv[12]),stoi(argv[13]));
    for(int i=14;i<argc;i++){
        string label=argv[i];
        if(run.lag){
            run.run(i-14,label);
            run.measured=run.decisions;
            fill(run.flags.begin(),run.flags.end(),0);
            assert(argc==15);
        }
        run.run(i-14,label);
    }
    run.save();
}
