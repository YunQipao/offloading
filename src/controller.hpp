#pragma once
#include "kernel.hpp"
using Jobs=vector<Job>;
using Order=vector<int>;
struct Config {
 string label;
 int query; // 0 never, 1 always, 2 adaptive, 3 bandwidth screen + adaptive
 int search; // 0 no copy, 2 group+local, 3 first-trigger
 bool protect,merge=true,menu=true;
};
struct Monitor {
 i64 queries=0,probes=0,offers=0,accepted=0,ns=0,write=0,tests=0;
};
struct Estimate{
 double h=.5,r=.05;
 void update(bool hit,bool other){h+=(hit-h)/128;r+=(other-r)/128;}
};
template<int M>struct Online:Scheduler<M>{
 using Base=Scheduler<M>;
 using Base::st;using Base::trial;using Base::keep;using Base::net;
 using Base::missing;using Base::links;using Base::site;using Base::proposing;using Base::capture;
 using Base::schedule;using Base::locate;
 Config config;
 i64 tried=0,positive=0,swaps=0,linkedOn=0,crossOn=0;
 i64 available=0;
 Estimate prior[5];
 Monitor tick;
 deque<pair<i64,i64>> demand;
 Online(const Net&n,const Config&c):Base(n,{c.label,true,c.merge,2,true},nullptr),config(c){}
 bool better(const Costs&a,const Costs&b)const{
  return make_tuple(-a.on,a.extra,a.lat,a.tx)<make_tuple(-b.on,b.extra,b.lat,b.tx);
 }
#include "group.inc"
 // The lookup decision cannot access the current result, key, match indicator,
 // size of the result, scenario probability, or future inputs.
 bool check(int d,int app,int mc,i64 now,i64 due,bool probe){
   if(config.query<2)return config.query==1;
   if(probe)return true;
   i64 t=max(st.cpu[d],now)+net.cpu(25,d);
   auto x=prior[app];
   if(t>due||x.h*mc<=25)return false;
   Block typ{-1,mc,200};
   i64 skip=locate(st,typ,d,now,due,-1,false).finish;
   if(skip>due)return true;
   i64 miss=locate(st,typ,d,t,due,-1,false).finish;
   if(miss>due)return false;
   return t+(1.-x.h)*(miss-t)+x.r*(net.prop[d]+net.wire(200))<skip;
 }
 i64 pay(Jobs&q,i64 now){
   if constexpr(M==35)return now;
   // Query decisions are irrevocable and masked inputs can only enter the
   // scheduler after their lookup has completed. Use a conservative barrier.
   // A design prior for H/X: at most two copies per key on ten servers,
   // 200 kB results and 400 MC work. Never read the actual mask for screening.
   if(config.query==3){
     int fast=max_element(net.mhz.begin(),net.mhz.begin()+net.nodes)-net.mhz.begin();
     if(8*net.wire(200)>=10*net.cpu(400,fast)){
       for(auto &j:q)for(int i=0;i<j.n;i++)j.b[i].cached=0;
       return now;
     }
   }
   i64 end=now;
   for(auto &j:q)for(int i=0;i<j.n;i++){
    auto &b=j.b[i];int d=j.dst;
    if(!check(d,j.app,b.mc,now,j.due,b.probe)){b.cached=0;continue;}
    tick.queries++;st.cpu[d]=max(now,st.cpu[d])+net.cpu(25,d);
    end=max(end,st.cpu[d]);
   }
   // All probes paid for in an adaptive arm. No probe feedback from a later epoch.
   if(config.query>=2)for(auto&j:q)for(int i=0;i<j.n;i++)if(j.b[i].probe){
     auto mask=j.b[i].cached;
     prior[j.app].update(mask!=0,mask&&!(mask&(1<<j.dst)));tick.probes++;
   }
   return end;
 }
 Result run(Jobs&q,i64 release,i64 cadence,bool prepaid=false){
   auto start=Clock::now();tick={};
   i64 now=max(available,release),work=0;
   for(auto&x:q){assert(x.at<=release);st.budget+=x.mc;work+=net.cpu(x.mc,x.dst);}
   if(config.search&&config.protect){
     while(!demand.empty()&&demand.front().first<=release-6*cadence)demand.pop_front();
     demand.emplace_back(release,work);
   }
   if(!prepaid)now=pay(q,now);
   available=now;st.reset(now);
   int n=q.size();
   Result best(n);
   site.clear();proposing=true;capture=false;
   // Single requests without an outstanding computation have no alternative order or copy.
   if(n==1&&q[0].n==1&&(!config.search||q[0].b[0].cached||!st.get(q[0].b[0].key,false))){
     Order order{0};schedule(st,q,order,0,0,now,best,nullptr);best.tries=1;
   }else{
    Order order(n),winner;Result alt(n);
    int num=0;
    for(int mode=0;mode<(config.menu?4:1);mode++){
      iota(order.begin(),order.end(),0);
      auto priority=[&](int j)->i64{
       auto &x=q[j];if(mode==1)return x.due;if(mode==2)return x.mc;
       return x.due-net.cpu(x.mc,x.dst);
      };
      if(mode)sort(order.begin(),order.end(),[&](int i,int j){
       auto x=priority(i),y=priority(j);return x==y?i<j:x<y;
      });
      if(mode&&order==winner&&(best.selected>0||q.front().n==1))continue;
      trial=st;schedule(trial,q,order,mode,0,now,alt,nullptr);num++;
      if(num==1||better(alt.score,best.score)){
       best=alt;winner=order;keep=trial;best.selected=mode;
      }
    }
    bool commit=false;
    if(config.search&&best.score.on<n){
     // placement uses trial, not keep. Its accepted state is returned in st.
     auto candidate=placement(q,now,winner,best.selected);
     num+=candidate.tries;
     if(candidate.score.on>best.score.on){
       tick.offers++;
       commit=true;
       if(config.protect){
         i64 residual=0,forecast=0;
         for(int v=0;v<net.nodes;v++){
           residual+=max(0LL,st.cpu[v]-release-cadence);
           if(st.cpu[v]>max(keep.cpu[v],release+cadence))commit=false;
           for(int u=0;u<net.nodes;u++)if(st.wire[v][u]>max(keep.wire[v][u],release+cadence))commit=false;
         }
         for(auto x:demand)forecast+=x.second;
         i64 count=min(6LL,1+(release-demand.front().first)/cadence);
         if(residual+divideup(forecast,count)<=net.nodes*cadence)commit=true;
       }
       if(commit){tick.accepted++;best=candidate;}
     }
    }
    if(!commit)swap(st,keep);
    best.tries=num;
   }
   assert(5*st.used<=st.budget);
   best.score.look=tick.queries*25;tick.tests=best.tries;
   tick.ns=elapsed_ns(start);
   return best;
 }
};
