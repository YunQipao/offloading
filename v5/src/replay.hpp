#pragma once
#include "flow.hpp"
#include <filesystem>
#include <functional>

// All arms share future-blind job metadata. The cache mask is withheld until
// an admitted query releases the task. Pair results by original arrival index.
using Masks=vector<uint16_t>;
struct Ledger{
 Costs c;
 i64 refs=0,ind=0,exec=0,paid=0,offers=0,accepted=0,ns=0,epochs=0,tests=0;
 double u=0;
 vector<uint32_t> delay;
 void record(const Jobs&q,const Result&r,const Monitor&t,const vector<size_t>&ix,int bit,Masks&flags){
    c.add(r.score);paid+=t.queries;offers+=t.offers;accepted+=t.accepted;
    ns+=t.ns;tests+=t.tests;epochs++;int ok=0;
    for(size_t i=0;i<q.size();++i){
        auto&j=q[i];refs+=j.n;ind+=j.mc;
        i64 dt=r.finish[i]-j.at;assert(dt>=0 && dt/100<UINT32_MAX-1);
        delay.push_back((dt+50)/100);
        if(r.finish[i]<=j.due){flags.at(ix[i])|=1u<<bit;ok++;}
    }
    assert(r.score.on==ok);
 }
 double p95(){
    auto it=delay.begin()+delay.size()*95/100;
    nth_element(delay.begin(),it,delay.end());return *it/10.;
 }
};
struct Replay {
 int seed;string env,root;
 Net network;
 vector<Online<10>> online;
 vector<Flow> flow;
 vector<Ledger> logs;
 i64 gap=0,prev=-1;
 Masks flags;
 u64 hash=1469598103934665603ULL;
 Replay(int s,const string&dest,const string&name,const Net&net,const vector<Config>&arms):
 seed(s),env(name),root(dest),network(net),flow(arms.size()),logs(arms.size()){
   assert(arms.size()>0&&arms.size()<=16);online.reserve(arms.size());
   for(const auto&c:arms)online.emplace_back(network,c);
 }
 Replay(const Replay&)=delete;
 void writes(int arm,i64 kb,double fee){
   logs.at(arm).exec+=kb;logs.at(arm).u+=fee;
 }
 auto emitter(size_t i){
   return [this,i](auto&q,auto&r,auto&w,auto&ix){logs[i].record(q,r,w,ix,i,flags);};
 }
 // Optional provider is indexed by arm and input key. No outcome enters the hash.
 template<class Fn>
 void dispatch(const Jobs&jobs,i64 release,i64 step,bool measured,Fn mask){
   if(jobs.empty())return;
   assert(release>=prev && step>0);gap=step;prev=release;
   size_t off=flags.size();if(measured)flags.resize(off+jobs.size());
   mix(hash,release);mix(hash,measured);
   for(auto &j:jobs){
      mix(hash,j.at);mix(hash,j.due);mix(hash,j.dst);mix(hash,j.app);mix(hash,j.n);
      for(int k=0;k<j.n;k++){
        auto &b=j.b[k];mix(hash,b.key+2);mix(hash,b.mc);mix(hash,b.kb);mix(hash,b.probe);
      }
   }
   auto batch=jobs;
   for(size_t a=0;a<online.size();++a){
     for(size_t t=0;t<batch.size();t++)for(int k=0;k<batch[t].n;k++)
        batch[t].b[k].cached=mask(a,jobs[t].b[k]);
     flow[a].receive(online[a],batch,release,step,off,measured,emitter(a));
   }
 }
 void feed(const Jobs&jobs,i64 release,i64 step,bool measured){
   dispatch(jobs,release,step,measured,[](size_t,const Block &b){return b.cached;});
 }
 void finish(){
    namespace fs=std::filesystem;
    fs::create_directories(root+"/private");
    string id=env+"_"+to_string(seed);
    ofstream out(root+"/scores_"+id+".csv");
    ofstream pair(root+"/pairs_"+id+".csv");
    out<<setprecision(14)<<"seed,env,method,hash,n,on_time,mean_ms,p95_ms,blocks,ind_mc,base_mc,extra_mc,lookup_mc,queries,hits,joins,copies,offers,accepted,tx_kb,write_kb,U,epochs,tests,us_job\n";
    pair<<"seed,env,new,reference,n,rescued,harmed,net\n";
    size_t n=flags.size();assert(n);
    for(size_t i=0;i<online.size();i++){
      auto&w=online[i];auto&m=w.config;
      flow[i].advance(w,numeric_limits<i64>::max(),gap,emitter(i));
      auto&a=logs[i];auto&c=a.c;
      assert(a.delay.size()==n&&c.base+c.extra+c.exposed==a.ind);
      assert(c.hits<=a.paid&&a.paid<=a.refs&&c.look==25*a.paid);
      assert(5*w.st.used<=w.st.budget&&a.accepted<=a.offers);
      if(!m.search)assert(c.extra==0);
      if(!m.query)assert(!a.paid);
      out<<seed<<","<<env<<","<<m.label<<","<<hash<<","<<n<<","<<c.on<<","<<c.lat/(1000.*n)<<","<<a.p95()<<","<<a.refs<<","<<a.ind<<","<<c.base<<","<<c.extra<<","<<c.look<<","<<a.paid<<","<<c.hits<<","<<c.joins<<","<<c.opens<<","<<a.offers<<","<<a.accepted<<","<<c.tx<<","<<a.exec<<","<<a.u<<","<<a.epochs<<","<<a.tests<<","<<a.ns/(1000.*n)<<"\n";
      for(size_t j=0;j<i;j++){
        int wins=0,lost=0;
        for(auto f:flags){bool x=f&(1<<i),y=f&(1<<j);wins+=x&&!y;lost+=y&&!x;}
        assert(wins-lost==c.on-logs[j].c.on);
        pair<<seed<<","<<env<<","<<m.label<<","<<online[j].config.label<<","<<n<<","<<wins<<","<<lost<<","<<wins-lost<<"\n";
      }
    }
    ofstream save(root+"/private/"+id+".u16",ios::binary);
    save.write((char*)flags.data(),n*2);save.close();out.close();pair.close();
    assert(save&&out&&pair);
    cout<<id<<" "<<n<<" "<<hash<<endl;
 }
};
