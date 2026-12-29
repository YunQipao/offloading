#include "replay.hpp"
#include "he.hpp"
#include "pricing.hpp"
namespace fs=std::filesystem;
using Masks10=vector<uint16_t>;

struct SlowHe {
    vector<he::Frame> rates;
    he::Slots plans{};
    he::Solution last{};
    he::Prob pred;
    he::Mask placed;
    explicit SlowHe(const BEnv&e,int frames):rates(he::exact_rates(e,frames)),pred(e.total),placed(e.total){
        he::env=&e;
    }
    int step(int f,const BStream&str){
        int accepted=0;
        if(f==2)placed=str.cache;
        if(f>=3)accepted=he::update(rates[f-1],pred,placed,plans).accepted;
        he::valid(placed);
        // Previous observations alone determine the slow decision. Fast slot
        // plans are retained only to initialize the next frame's surrogate.
        const auto hit=he::hit(placed,pred);
        he::Count k;
        for(int l=0;l<he::T;l++){
           double val=he::pgd(rates[f][l],hit,last,k);
           if(val>=he::INF)for(int j=0;j<he::K;j++)last.y[j]=hit.any[j/he::N]*he::env->work[j/he::N]>he::ws;
           plans[l]=last;
        }
        return accepted;
    }
};
struct Arm {
 string name;
 double weight,limit;
 int guard;
};
// New frame prices are in seconds per unit station capacity, as in Eq. (10).
const vector<Arm> configs={
    {"v4",0,1,0},{"static",0,0,0},{"he",.1,1,0},{"free",0,1,0},
    {"price",.01,1,0},{"cap",.01,.08,0},{"joint",.01,.08,1},
    {"strong",.1,.08,0},{"mid",.025,.08,0}
};
void experiment(const BEnv&e,const string&dir,int frames,bool drift){
    const string env=drift?"b_switch":"b80";
    const int seed=e.seed;
    BStream str(e,80,75);
    Net n;n.B=true;n.nodes=10;
    for(int i=0;i<10;i++){n.mhz[i]=e.mhz[i];n.prop[i]=e.prop[i];}
    RNG probes(40013ULL+seed);
    vector<Config> labels;
    vector<Placement> pol;
    for(auto &m:configs){
       labels.push_back({m.name,3,2,true,true,true,m.guard});
       pol.emplace_back(10,e.total);
    }
    Replay run(seed,dir,env,n,labels);
    SlowHe heplan(e,frames);
    fs::create_directories(dir);
    ofstream trace(dir+"/updates_"+env+"_"+to_string(seed)+".csv");
    trace<<setprecision(14)<<"seed,env,frame,method,n,write_kb,U,max_new_fraction,max_fill,global_hits,local_hits,accepted,plan_ms\n";
    array<double,5> arrivals{};
    const int fast=*max_element(e.mhz.begin(),e.mhz.end());
    for(int f=1;f<=frames;f++){
       if(drift)str.pct=f>=17&&f<=32?20:80;
       auto begin=Clock::now();
       for(size_t a=3;a<pol.size();a++)if(a!=6)
          pol[a].observe(str.freq,str.observed,e.cls,arrivals);
       // Five independent history estimators, joint reuses the cap estimator.
       auto observe_us=elapsed_ns(begin)/5000.;
       begin=Clock::now();str.next(f);
       auto baseline_us=elapsed_ns(begin)/1000.;
       vector<i64> global(pol.size()),local(pol.size());
       vector<he::Delta> delta(pol.size());vector<int> changes(pol.size());
       vector<double> maxfrac(pol.size()),maxfill(pol.size()),us(pol.size());
       for(size_t a=0;a<pol.size();a++){
           begin=Clock::now();
           auto&m=pol[a];auto old=m.mask;
           if(a==0)m.mask=str.cache;
           else if(a==1){if(f==2)m.mask=str.cache;}
           else if(a==2){changes[a]=heplan.step(f,str);m.mask=heplan.placed;}
           else if(a==6){m.mask=pol[5].mask;changes[a]=changes[5];}
           else if(f==2)m.mask=str.cache;
           else if(f>2){
              auto value=[&](int k,int v,bool replica){
                 const double compute=double(e.work[e.cls[k]])/fast;
                 double transfer=(e.prop[v]+e.size[k]*8.)*1e-6;
                 double local=min(compute,transfer)/10.;
                 // The network-wide benefit must not depend on which server
                 // is the last owner. Use a single common reference link.
                 double shared=max(0.,compute-(.02+8e-6*e.size[k]));
                 return m.memory[k]*(local+(replica?0.:shared));
              };
              changes[a]=m.update(e.size,e.space,value,configs[a].weight,configs[a].limit,f%10);
           }
           us[a]=elapsed_ns(begin)/1000.+(a==0?baseline_us:a>=3?observe_us:0);
           if(a==6)us[a]=us[5];
           he::valid(m.mask);delta[a]=he::updates(m.mask,old);
           if(f>4)run.writes(a,delta[a].writes,delta[a].u);
           array<i64,10> writes{},used{};
           for(int k=0;k<e.total;k++)for(unsigned x=m.mask[k];x;x&=x-1){
              int v=__builtin_ctz(x);used[v]+=e.size[k];
              if(!(old[k]&(1<<v)))writes[v]+=e.size[k];
           }
           assert(accumulate(writes.begin(),writes.end(),0LL)==delta[a].writes);
           for(int v=0;v<10;v++){
              maxfrac[a]=max(maxfrac[a],double(writes[v])/e.space[v]);
              maxfill[a]=max(maxfill[a],double(used[v])/e.space[v]);
           }
           assert(maxfill[a]<=1. && (f<=2 || maxfrac[a]<=configs[a].limit+1.e-10));
       }
       Jobs jobs;arrivals.fill(0);i64 tick=0;
       auto dispatch=[&](){
          if(jobs.empty())return;
          run.dispatch(jobs,tick,10000,f>4,[&](size_t a,const Block&b){return b.key<0?uint16_t(0):pol[a].mask[b.key];});
          jobs.clear();
       };
       for(auto&x:e.frames[f]){
          int key=str.get(x);arrivals[x.app]++;
          i64 u=divideup(x.stamp,10000)*10000;
          if(u!=tick){dispatch();tick=u;}
          Job j{};j.at=x.stamp;j.n=1;j.app=x.app;j.dst=x.site;j.mc=e.work[x.app];
          j.due=j.at+3*n.cpu(j.mc,j.dst)/2;
          j.b[0]={key,j.mc,key<0?200:e.size[key],0,ur(probes)<.025};
          if(key>=0)for(size_t a=0;a<pol.size();a++){
            uint16_t mask=pol[a].mask[key];
            global[a]+=mask!=0;local[a]+=bool(mask&(1u<<x.site));
          }
          jobs.push_back(j);
       }
       dispatch();
       for(int k=0;k<e.total;k++)heplan.pred[k]=str.freq[k]/arrivals[e.cls[k]];
       for(size_t a=0;a<pol.size();a++){
          trace<<seed<<","<<env<<","<<f<<","<<configs[a].name<<","<<e.frames[f].size()<<","
               <<delta[a].writes<<","<<delta[a].u<<","<<maxfrac[a]<<","<<maxfill[a]<<","
               <<global[a]<<","<<local[a]<<","<<changes[a]<<","<<us[a]/1000.<<"\n";
       }
    }
    trace.close();assert(trace);run.finish();
}
int main(int argc,char**argv){
    assert(argc>=3);int seed=stoi(argv[1]);
    int nf=argc>3?stoi(argv[3]):48;assert(nf>=5&&nf<=48);
    BEnv e(seed,nf);
    experiment(e,argv[2],nf,seed>=8050&&seed<8100);
}
