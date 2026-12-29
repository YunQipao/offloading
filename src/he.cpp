// He et al. native optimization and separate discrete B80 replay.
// Reuse v3's control policies, timing model and data structures exactly.
#include "he.hpp"
#define main he_unused_cache_v3_main
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#include "cache_v3.cpp"
#pragma GCC diagnostic pop
#undef main

namespace he {
// Finite differences check (4),(6) and the pre-factored (21) used by KKT.
void self_check(){
 auto agrees=[](double x,double y){assert(fabs(x-y)<1.e-7*max(1.,fabs(x)));};
 for(bool search:{false,true})for(double q:{.1,1.,1.5})for(double h:{.2,.5,.75}){
   double w=400,f=1000,d=1.e-5;
   auto eval=[=](double r,double c,double p){return term(w,p,r,c,search).cost;};
   auto v=term(w,h,q,f,search);
   agrees(v.dq,(eval(q+d,f,h)-eval(q-d,f,h))/(2*d));
   agrees(v.df,(eval(q,f+d,h)-eval(q,f-d,h))/(2*d));
   agrees(v.dh,(eval(q,f,h+d)-eval(q,f,h-d))/(2*d));
   if(search){
     Curve c;c.constant=w/f;c.den={f-q*(ws+w)};c.lin={q*w};
     c.num={q*w*((ws+w)*f-q*.5*(ws*ws+2*ws*w))/f};
     agrees(c.benefit(h),-v.dh);
   }
 }
 assert(term(400,.5,2.5,1000,false).cost>=INF);
 assert(term(400,.5,5,1000,true).cost>=INF);
 double z[]={.8,.6,-.5};project<3>(z,1,0);
 agrees(z[0],.6);agrees(z[1],.4);agrees(z[2],0.);
}
struct Result {
 int slots=0,unstable=0,trueBad=0,look=0,active=0;
 double D=0,actual=0,U=0;
 i64 writes=0;
 Count k;
 void add(const Result&z){
   slots+=z.slots;unstable+=z.unstable;trueBad+=z.trueBad;
   active+=z.active;look+=z.look;
   D+=z.D;actual+=z.actual;U+=z.U;writes+=z.writes;
   k.steps+=z.k.steps;k.reset+=z.k.reset;k.solved+=z.k.solved;k.gain+=z.k.gain;
 }
 static const char* fields(){return "slots,D_s,U,J_s,writes_GB,unstable,true_stable_D_s,true_unstable,steps,resets,stable_D_s,pgd_gain_s,search_cells,true_D_s,true_J_s,active_cells";}
 void row(ostream&out)const{
   double frames=slots/double(T);
   out<<slots<<',';
   if(!unstable)out<<D/slots;
   out<<','<<U/frames<<',';
   if(!unstable)out<<D/slots+eta*U/frames;
   out<<','<<writes/1.e6/frames<<','<<unstable<<',';
   if(trueBad<slots)out<<actual/(slots-trueBad);
   out<<','<<trueBad<<','<<k.steps<<','<<k.reset<<',';
   if(unstable<slots)out<<D/(slots-unstable);
   out<<','<<k.gain/max(1,k.solved)<<','<<look<<',';
   if(!trueBad)out<<actual/slots;
   out<<',';
   if(!trueBad)out<<actual/slots+eta*U/frames;
   out<<","<<active;
 }
};
enum Which {PROP,STATIC,DENSITY,NOR,RESTART,NOC};
const string methods[]={"prop","static","density","nor","restart","noc_half"};
struct Planner {
 Solution last;
 Result totals;
 Slots plans;
 Result evaluate(const Frame&r,const Hit&pred,const Hit&truth,const Delta&cost,Which m){
   Result z;z.U=cost.u;z.writes=cost.writes;
   for(int l=0;l<T;l++){
     double d=0,act=0;
     if(m==NOC){
       // No collaboration. No remote costs. Apply paper's 0.5x load only here.
       for(int n=0;n<N;n++){
         double load=0;
         for(int a=0;a<A;a++)load+=r[l].r[a*N+n]*env->work[a];
         for(int a=0;a<A;a++){
           int i=a*N+n;double w=env->work[a],rate=r[l].r[i],q=.5*rate;
           double f=env->mhz[n]*rate*w/load;
           last.f[i]=f/env->mhz[n];last.lam[i]=rate/r[l].sum[a];
           auto v0=term(w,0,q,f,false),v1=term(w,pred.local[i],q,f,true);
           last.y[i]=v1.cost<v0.cost;
           auto v=last.y[i]?v1:v0,u=term(w,truth.local[i],q,f,last.y[i]);
           if(v.cost>=INF)d=INF;else d+=last.lam[i]*v.cost;
           if(u.cost>=INF)act=INF;else act+=last.lam[i]*u.cost;
         }
       }
     }else{
       d=pgd(r[l],pred,last,z.k,m==RESTART);
       if(d>=INF)for(int i=0;i<K;i++)last.y[i]=pred.any[i/N]*env->work[i/N]>ws;
       act=objective(r[l],truth,last,false);
     }
     for(int n=0;n<N;n++){
       double u=0;for(int a=0;a<A;a++)u+=last.f[a*N+n];
       assert(fabs(u-1)<1.e-6);
     }
     for(int a=0;a<A;a++){
       double u=0;for(int n=0;n<N;n++)u+=last.lam[a*N+n];
       assert(fabs(u-1)<1.e-6);
     }
     plans[l]=last;
     for(auto u:last.lam)z.active+=u>1.e-6;
     z.slots++;z.look+=count(last.y.begin(),last.y.end(),true);
     if(d>=INF)z.unstable++;else z.D+=d;
     if(act>=INF)z.trueBad++;else z.actual+=act;
   }
   return z;
 }
};
// Discrete realization. Each node runs a work-conserving weighted fair queue.
// Virtual tags depend solely on predicted work and the planned CPU share.
// Actual hit status and processing time are resolved at dispatch.
struct Task {
 InputEx x;int id;double tag;bool query;
};
struct Server {
 deque<Task> q[A];AV tail{};
 double v=0;
 i64 end=0;
 int best=-1;
 void push(const InputEx&x,int id,double charge,bool search){
   int a=x.h.app;
   double f=tail[a]=max(v,tail[a])+charge;
   q[a].push_back({x,id,f,search});
   if(best<0||q[a].front().tag<q[best].front().tag)best=a;
 }
 Task pop(){
   assert(best>=0);
   Task t=q[best].front();q[best].pop_front();v=t.tag;
   best=-1;
   for(int a=0;a<A;a++)if(!q[a].empty()&&(best<0||q[a].front().tag<q[best].front().tag))best=a;
   return t;
 }
};
struct Replay {
 Server cpu[N];
 Policy links;
 RNG route;
 vector<uint8_t> flags;
 vector<int> delay;
 i64 offsite=0;
 Replay(const BEnv&e):links(e,ALWAYS),route(3305000ULL+e.seed){}
 int dest(int d,int a,const R&r,const Solution&s){
   int i=a*N+d;
   double u=ur(route),p=r.r[i]/r.sum[a],stay=s.lam[i]/p;
   if(u<stay)return d;
   double w=0;
   for(int n=0;n<N;n++)w+=max(0.,s.lam[a*N+n]-r.r[a*N+n]/r.sum[a]);
   double pick=(u-stay)/(1-stay)*w;
   int last=-1;
   for(int n=0;n<N;n++){
     double surplus=s.lam[a*N+n]-r.r[a*N+n]/r.sum[a];
     if(surplus<=0)continue;
     last=n;pick-=surplus;if(pick<=0)return n;
   }
   assert(last>=0);return last;
 }
 void advance(i64 tick){
   for(;;){
     i64 t=tick;int v=-1;
     for(int n=0;n<N;n++)if(cpu[n].best>=0&&cpu[n].end<t){v=n;t=cpu[n].end;}
     if(v<0)return;
     auto task=cpu[v].pop();
     auto &x=task.x;
     assert(t>=x.h.tick);
     int a=x.h.app,d=x.h.dst;
     bool query=task.query,hit=query&&x.mask,local=hit&&(x.mask&(1u<<v));
     cpu[v].end=t+(query?links.lookup[v]:0)+(hit?0:links.work[a][v]);
     i64 finish=cpu[v].end;
     if(task.id>=0)links.s.tx=0;
     if(hit&&!local){
       int best=-1;i64 eta=numeric_limits<i64>::max();
       for(unsigned b=x.mask;b;b&=b-1){
         int src=__builtin_ctz(b);i64 tm=links.arrive(src,v,finish,x.kb);
         if(tm<eta){best=src;eta=tm;}
       }
       finish=links.send(best,v,finish,x.kb);
     }
     finish=links.send(v,d,finish,x.kb);
     if(task.id>=0){
       auto &s=links.total;s.tx+=links.s.tx;
       s.n++;s.us+=finish-x.at;s.queue+=t-x.h.tick;
       s.on+=(flags[task.id]=finish<=x.h.due);
       s.queries+=query;s.hits+=hit;s.local+=local;
       s.base+=hit?0:env->work[a];s.search+=query?25:0;
       offsite+=d!=v;
       delay.push_back(int((finish-x.at+50)/100));
     }
   }
 }
 void submit(InputEx x,bool measured,const R&r,const Hit&pred,const Solution&s,uint16_t storage){
   advance(x.h.tick);
   int a=x.h.app,v=dest(x.h.dst,a,r,s),i=a*N+v;
   double work=env->work[a];
   if(s.y[i])work=ws+(1-pred.any[a])*work;
   x.mask=storage;
   auto &c=cpu[v];c.end=max(c.end,x.h.tick);
   c.push(x,measured?int(flags.size()):-1,work/s.f[i],s.y[i]);
   if(measured)flags.push_back(0);
 }
 double p95(){
   auto mid=delay.begin()+delay.size()*95/100;
   nth_element(delay.begin(),mid,delay.end());return *mid/10.;
 }
};
void run_he(const BEnv&e,int nf,string dir){
 env=&e;self_check();
 fs::create_directories(dir+"/private");
 string suffix="_"+to_string(e.seed);
 ofstream common(dir+"/he_common"+suffix+".csv"),native(dir+"/he_native"+suffix+".csv"),
          frames(dir+"/he_frames"+suffix+".csv"),saved(dir+"/private/prop"+suffix+".u8",ios::binary);
 assert(common&&native&&frames&&saved);
 native<<setprecision(14)<<"seed,method,"<<Result::fields()<<"\n";
 frames<<setprecision(14)<<"seed,method,frame,hash,"<<Result::fields()<<",am_rounds,proposed,accepted,skipped,am_initial,am_final,shock\n";
 common<<setprecision(14)<<"seed,method,hash,n,on_time,mean_ms,p95_ms,queries,hits,base_mc,search_mc,tx_kb,write_kb,local_hits,merged,mean_queue_ms,prop_offsite\n";
 auto rates=exact_rates(e,nf);
 BStream str(e,80,75);
 RNG probes(40013ULL+e.seed);
 vector<Policy> v3;
 for(int mode:{ADAPT,ALWAYS,MERGE,MERGE})v3.emplace_back(e,mode);
 Replay replay(e);
 u64 hash=1469598103934665603ULL;
 Mask prop(e.total),fixed(e.total),empty(e.total),noc(e.total);
 Prob pred(e.total),truth(e.total),zipf(e.total);
 for(int a=0;a<A;a++){
   double sum=0;int o=e.offset[a];
   for(int j=0;j<e.k[a];j++)sum+=(zipf[o+j]=pow(j+1,-e.zipf[a]));
   for(int j=0;j<e.k[a];j++)zipf[o+j]*=.8/sum;
 }
 Planner plans[6];
 vector<InputEx> jobs;vector<uint8_t> flags;
 for(int f=1;f<=nf;f++){
   Mask previous=str.cache;str.next(f);Delta density_delta=updates(str.cache,previous);assert(density_delta.writes==str.written);
   bool measured=f>4;
   for(auto &p:v3)p.start(str.written,(f-1)*FRAME,{});
   Mask old=prop;
   Report rep;
   if(f==2)fixed=prop=str.cache;
   if(f>=3)rep=update(rates[f-1],pred,prop,plans[PROP].plans);
   valid(prop);
   Delta change=updates(prop,old);
   if(measured)replay.links.total.writes+=change.writes;
   Mask prev=noc;
   vector<pair<double,int>> ranking;
   for(int k=0;k<e.total;k++)if(pred[k]>0)ranking.emplace_back(-pred[k]/e.size[k],k);
   sort(ranking.begin(),ranking.end());
   noc.assign(e.total,0);array<int,N> used{};
   for(auto item:ranking){
     int k=item.second;
     for(int n=0;n<N;n++)if(used[n]+e.size[k]<=e.space[n]){used[n]+=e.size[k];noc[k]|=1u<<n;}
   }
   valid(noc);
   for(int k=0;k<e.total;k++)truth[str.order[k]]=zipf[k];
   auto pp=hit(prop,pred);array<Result,6> metrics;
   for(Which m:{PROP,STATIC,DENSITY,NOR,RESTART,NOC}){
     const Mask &x=m==STATIC?fixed:m==DENSITY?str.cache:m==NOR?empty:m==NOC?noc:prop;
     Delta cost;
     if(m==PROP||m==RESTART)cost=change;
     if(m==STATIC&&f==2)cost=updates(x,empty);
     if(m==DENSITY)cost=density_delta;
     if(m==NOC)cost=updates(x,prev);
     Result z=plans[m].evaluate(rates[f],hit(x,pred),hit(x,truth),cost,m);
     if(measured)plans[m].totals.add(z);
     metrics[m]=z;
   }
   jobs.clear();AV all{};
   for(auto &x:e.frames[f]){
     int k=str.get(x);all[x.app]++;
     i64 now=divideup(x.stamp,10000)*10000;
     i64 due=x.stamp+3*v3[0].work[x.app][x.site]/2;
     uint16_t mask=k<0?0:str.cache[k];
     jobs.push_back({{now,due,x.site,x.app},x.stamp,k,k<0?200:e.size[k],mask,mask,ur(probes)<1./PROBE_INTERVAL});
     int l=(x.stamp-(f-1)*FRAME)/(30*SECOND);
     replay.submit(jobs.back(),measured,rates[f][l],pp,plans[PROP].plans[l],k<0?0:prop[k]);
   }
   for(Which m:{PROP,STATIC,DENSITY,NOR,RESTART,NOC}){
     const Result& z=metrics[m];
     frames<<e.seed<<','<<methods[m]<<','<<f<<','<<str.fingerprint<<',';
     z.row(frames);frames<<',';
     if(m==PROP)frames<<rep.am<<','<<rep.proposed<<','<<rep.accepted<<','<<rep.unstable<<','<<rep.first<<','<<rep.final;
     else frames<<",,,,,";
     frames<<','<<shock(f)<<'\n';
   }
   mix(hash,str.fingerprint);
   flags.assign(jobs.size(),0);
   for(int i=0;i<4;i++){
      if(i==3)for(auto&x:jobs)x.key=-1;
      v3[i].frame(jobs,flags,measured);
   }
   for(int k=0;k<e.total;k++)pred[k]=str.freq[k]/all[e.cls[k]];
 }
 replay.advance(numeric_limits<i64>::max());
 assert(replay.flags.size()==size_t(v3[0].total.n));
 assert(accumulate(replay.flags.begin(),replay.flags.end(),0LL)==replay.links.total.on);
 saved.write((const char*)replay.flags.data(),replay.flags.size());
 auto print=[&](string method,const Stats&s,double p95){
   assert(s.n==v3[0].total.n&&s.search==25*s.queries);
   common<<e.seed<<','<<method<<','<<hash<<','<<s.n<<','<<s.on<<','<<s.us/(1000.*s.n)<<','<<p95<<','<<s.queries<<','<<s.hits<<','<<s.base<<','<<s.search<<','<<s.tx<<','<<s.writes<<','<<s.local<<','<<s.merged<<','<<s.queue/(1000.*s.n)<<',';
   if(method=="prop")common<<replay.offsite;
   common<<'\n';
 };
 print("prop",replay.links.total,replay.p95());
 for(int i=0;i<4;i++)print(i==3?"independent":names[v3[i].mode],v3[i].total,v3[i].p95());
 for(Which m:{PROP,STATIC,DENSITY,NOR,RESTART,NOC}){
   native<<e.seed<<','<<methods[m]<<',';plans[m].totals.row(native);native<<'\n';
 }
 saved.close();frames.close();native.close();common.close();assert(common&&native&&frames&&saved);
 cout<<"He "<<e.seed<<" "<<hash<<" "<<replay.links.total.n<<" "<<replay.links.total.on<<endl;
}
}
int main(int argc,char**argv){
 if(argc<3)return 2;
 int seed=stoi(argv[1]),nf=argc>3?stoi(argv[3]):48;
 assert(nf>=5&&nf<=48);
 BEnv e(seed,nf);he::run_he(e,nf,argv[2]);
}
