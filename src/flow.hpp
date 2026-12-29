#pragma once
#include "controller.hpp"
#include <queue>

// A release event holds one task until its own paid searches are complete.
// Input masks are opaque to admission; probes feed back only at release.
struct Pending {
 i64 ready;
 int id;
 size_t index;
 bool measured;
 Job job;
 unsigned feedback;
 i64 queries;
 bool operator<(const Pending& b) const {
   return tie(ready,id)>tie(b.ready,b.id);
 }
};
struct Flow {
 priority_queue<Pending> pending;
 int serial=0;
 i64 cost=0;
 Jobs q;
 vector<size_t> index;
 template<class Submit> void advance(Online<10>& worker,i64 until,i64 cadence,Submit emit){
   while(!pending.empty()&&pending.top().ready<=until){
     auto begin=Clock::now();
     const auto t=pending.top().ready;
     q.clear();index.clear();i64 look=0;
     // Do not mix the accounting of preheat and measured tasks.
     const bool take=pending.top().measured;
     while(!pending.empty()&&pending.top().ready==t&&pending.top().measured==take){
       auto& e=pending.top();auto& j=e.job;
       q.push_back(j);index.push_back(e.index);
       for(unsigned b=e.feedback;b;b&=b-1){
         auto mask=j.b[__builtin_ctz(b)].cached;
         worker.prior[j.app].update(mask!=0,mask&&!(mask&(1<<j.dst)));
       }
       look+=e.queries;
       pending.pop();
     }
     auto r=worker.run(q,t,cadence,true);
     auto &w=worker.tick;
     assert(w.queries==0&&r.score.look==0);
     w.queries=look;r.score.look=25*look;
     w.ns=cost+elapsed_ns(begin);cost=0;
     if(take)emit(q,r,w,index);
   }
 }
 template<class Submit> void receive(Online<10>& w,const Jobs& jobs,i64 t,i64 gap,
                                     size_t start,bool measured,Submit emit){
   advance(w,t,gap,emit);
   auto timer=Clock::now();
   const i64 now=max(w.available,t);
   auto &net=w.net;
   const int fast=max_element(net.mhz.begin(),net.mhz.begin()+net.nodes)-net.mhz.begin();
   bool enabled=8*net.wire(200)<10*net.cpu(400,fast);
   for(size_t j=0;j<jobs.size();++j){
     Pending e{now,serial++,start+j,measured,jobs[j],0,0};
     int d=e.job.dst;
     for(int i=0;i<e.job.n;i++){
       auto& b=e.job.b[i];
       if(!enabled||!w.check(d,e.job.app,b.mc,now,e.job.due,b.probe)){
         b.cached=0;continue;
       }
       w.st.cpu[d]=max(now,w.st.cpu[d])+net.cpu(25,d);
       e.ready=w.st.cpu[d];e.queries++;
       if(b.probe)e.feedback|=1u<<i;
     }
     pending.push(e);
   }
   cost+=elapsed_ns(timer);
   advance(w,t,gap,emit);
 }
};
