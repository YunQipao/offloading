#include "flow.hpp"
#include <sstream>
namespace fs=std::filesystem;
constexpr u64 FNV=1469598103934665603ULL;
struct Output{
 int seed;string path;
 ofstream table,pairs,hour;
 Output(int s,string d):seed(s),path(d){
  fs::create_directories(d+"/private");string suf="_"+to_string(s)+".csv";
  table.open(d+"/methods"+suf);pairs.open(d+"/pairs"+suf);hour.open(d+"/hour"+suf);
  table<<setprecision(12)<<"seed,env,method,hash,n,on_time,blocks,mc,base_mc,extra_mc,lookup_mc,queries,hits,joins,copies,readers,cross_readers,tx_kb,write_kb,offers,accepted,mean_ms,p95_ms,epochs,mean_us,tests\n";
  pairs<<"seed,env,new,reference,n,rescued,harmed,net\n";
  hour<<"seed,env,hour,method,n,on_time,queries,hits,joins,copies,tx_kb\n";
 }
};
struct Acc{
 Costs c; Monitor extra;i64 n=0,blocks=0,epochs=0,mc=0;
 vector<int> delay;
 void add(const Jobs&q,const Result&r,Monitor u,vector<uint16_t>&flags,size_t ix,int bit,const vector<size_t>*order=nullptr){
   c.add(r.score);epochs++;n+=q.size();
   extra.queries+=u.queries;extra.probes+=u.probes;extra.tests+=u.tests;extra.ns+=u.ns;
   extra.offers+=u.offers;extra.accepted+=u.accepted;
   int ok=0;
   for(int i=0;i<int(q.size());i++){
    auto&j=q[i];blocks+=j.n;mc+=j.mc;auto f=r.finish[i];
    assert(f>=j.at && (f-j.at)<200000000000LL);
    if(f<=j.due){flags[order?order->at(i):ix+i]|=(1<<bit);ok++;}
    delay.push_back(int((f-j.at+50)/100));
   }
   assert(ok==r.score.on);
 }
};
template<int M>struct Trial{
 Output &files;Net net;string env;u64 hash=FNV; vector<Online<M>> s;
 vector<Flow> flows; i64 stride=0;
 vector<Acc> a;vector<uint16_t> flags;
 Trial(Output&f,Net n,string id,vector<Config> list):files(f),net(n),env(id){
   if constexpr(M==10){
     list.push_back({"async_gate",3,0,false});
     list.push_back({"async_first",3,3,true});
     list.push_back({"async_open",3,2,false});
     list.push_back({"async_full",3,2,true});
   }
   flows.resize(list.size());s.reserve(list.size());a.resize(list.size());
   for(auto c:list)s.emplace_back(net,c);
   if(id=="B80"){flags.reserve(5600000);for(auto &t:a)t.delay.reserve(5600000);}
 }
 auto collect(int i){
  return [this,i](auto &q, auto &z, auto &u, auto &ix){
    a[i].add(q,z,u,flags,0,i,&ix);
  };
 }
 void dispatch(const Jobs&q,i64 now,i64 gap,bool take){
  if(q.empty())return;
  size_t pos=flags.size();if(take)flags.resize(pos+q.size());
  for(int i=0;i<int(s.size());i++){
   if constexpr(M==10)if(s[i].config.label.find("async_")==0){
     stride=gap;
     flows[i].receive(s[i],q,now,gap,pos,take,collect(i));continue;
   }
   auto batch=q;auto z=s[i].run(batch,now,gap);
   if(take)a[i].add(batch,z,s[i].tick,flags,pos,i);
  }
 }
 void finish(){
  if constexpr(M==10)for(int i=0;i<int(s.size());i++)
    flows[i].advance(s[i],numeric_limits<i64>::max(),stride,collect(i));
  int n=flags.size();assert(n>0);string name=files.path+"/private/"+env+"_"+to_string(files.seed)+".u16";
  ofstream b(name,ios::binary);b.write((char*)flags.data(),2*n);b.close();assert(b.good());
  for(int i=0;i<int(s.size());i++){
   auto&m=s[i].config;auto &t=a[i];auto&c=t.c;auto &p=t.extra;
   assert(t.n==n&&c.on<=t.n&&t.mc==c.base+c.extra+c.exposed&&5*s[i].st.used<=s[i].st.budget);
   assert(c.look==p.queries*25&&c.hits<=t.blocks);
   if(m.search==0)assert(!c.opens&&!c.extra);
   if(!m.query)assert(!p.queries);
   auto it=t.delay.begin()+int(.95*n);nth_element(t.delay.begin(),it,t.delay.end());
   files.table<<files.seed<<","<<env<<","<<m.label<<","<<hash<<","<<n<<","<<c.on<<","<<t.blocks<<","<<t.mc<<","<<c.base<<","<<c.extra<<","<<c.look<<","<<p.queries<<","<<c.hits<<","<<c.joins<<","<<c.opens<<","<<c.readers<<","<<c.crossread<<","<<c.tx<<","<<(m.query?p.write:0)<<","<<p.offers<<","<<p.accepted<<","<<c.lat/(n*1000.)<<","<<*it/10.<<","<<t.epochs<<","<<p.ns/(1000.*t.epochs)<<","<<p.tests<<"\n";
   for(int j=0;j<i;j++){
    int w=0,l=0;for(auto x:flags){bool u=x&(1<<i),v=x&(1<<j);w+=u&&!v;l+=!u&&v;}
    assert(w-l==c.on-a[j].c.on);
    files.pairs<<files.seed<<","<<env<<","<<m.label<<","<<s[j].config.label<<","<<n<<","<<w<<","<<l<<","<<w-l<<"\n";
   }
  }
  cout<<env<<" "<<n<<" last "<<a.back().c.on<<endl;
 }
};
void road(Output&out,bool hot,int b,bool mixed){
 int seed=out.seed;
 Net net;net.nodes=30;net.mbps=b;net.mhz.fill(10000);
 string id=string("batch_")+(hot?"hot":"uniform")+"_"+to_string(b)+(mixed?"_mix":"_fixed");
 Trial<35> run(out,net,id,{{"fifo",0,0,false,true,false},{"merge",0,0,false},{"first",0,3,true},{"full",0,2,true}});
 RNG gen(1357902+seed),mixgen(2968701+seed);
 int size[500],density[500];
 for(int j=0;j<500;j++){size[j]=ui(gen,3,6);density[j]=ui(gen,400,450);}
 ifstream file("runs/A/private/a_"+to_string(seed)+"_"+to_string(hot?2:0)+".bin",ios::binary);assert(file);
 Jobs q; q.reserve(50);
 for(int i=0;i<5000;i++){
   array<int32_t,24> r;file.read((char*)r.data(),sizeof(r));assert(file.good());
   Job j{};j.at=i64(i/50)*30*SECOND;j.app=r[2];j.dst=(r[1]+j.app)%net.nodes;j.n=r[3];
   auto&h=run.hash;mix(h,j.at);mix(h,j.dst);mix(h,j.app);
   for(int z=0;z<j.n;z++){
     int k=r[1]*25+r[4+z];int mc=size[k]*8*density[k],kb=size[k]*1000;
     j.b[z]={k,mc,kb};j.mc+=mc;mix(h,k+2);mix(h,mc);mix(h,kb);
   }
   j.due=j.at+net.cpu(j.mc,j.dst)*(mixed?(11+4*ui(mixgen,0,2)):15)/10;mix(h,j.due);
   q.push_back(j);
   if(q.size()==50){run.dispatch(q,j.at,30*SECOND,true);q.clear();}
 }
 run.finish();
}
void timescale(Output&out,int frames){
 BEnv e(out.seed,frames);BStream str(e,80,75);
 Net n;n.B=true;n.nodes=10;for(int i=0;i<10;i++){n.mhz[i]=e.mhz[i];n.prop[i]=e.prop[i];}
 RNG probes(40013ULL+e.seed);
 Trial<10> run(out,n,"B80",{{"full",2,2,true}});
 Jobs jobs; jobs.reserve(20);i64 tick=0;
 for(int f=1;f<=frames;f++){
  str.next(f);
  if(f>4)for(auto &a:run.a)a.extra.write+=str.written;
  for(auto &x:e.frames[f]){
   int key=str.get(x);i64 u=divideup(x.stamp,10000)*10000;
   if(tick!=u){run.dispatch(jobs,tick,10000,f>4);jobs.clear();tick=u;}
   Job j{};j.at=x.stamp;j.n=1;j.app=x.app;j.dst=x.site;j.mc=e.work[x.app];
   j.due=j.at+3*n.cpu(j.mc,j.dst)/2;
   j.b[0]={key,j.mc,key<0?200:e.size[key],uint16_t(key<0?0:str.cache[key]),ur(probes)<.025};
   jobs.push_back(j);
  }
  run.dispatch(jobs,tick,10000,f>4);jobs.clear();mix(run.hash,str.fingerprint);
 }
 run.finish();
}
struct Curve{
 double hh[24];int workday=-1;
 Curve(){fill(hh,hh+24,1.);}
 void load(int seed){
  ifstream in(seed<7300?"data/days.csv":"data/new.csv");string str;
  while(getline(in,str)){
   replace(str.begin(),str.end(),',',' ');istringstream row(str);int s;string date;
   if(!(row>>s)||s!=seed)continue;
   row>>date>>workday;for(double &h:hh){row>>h;assert(h>0);h/=143.79444765760556;}
   return;
  }
  throw runtime_error("Missing daily series");
 }
};
void hybrid(Output&out,string env,int mbps,int pct,bool stream,bool ext,bool stress=false){
 // Twelve two-second windows represent each hour. No idle time is inserted.
 int seed=out.seed;
 RNG g(201166+seed),qgen(1899+seed),probes(982141+seed),shift(996633+seed),arrivals(914123+seed);
 Curve curve;if(ext)curve.load(seed);
 Net n;n.B=true;n.nodes=10;n.mbps=mbps;
 for(int v=0;v<10;v++){n.mhz[v]=ui(g,3000,7500);n.prop[v]=ui(g,10000,30000);}
 vector<Config> methods={{"merge",0,0,false},{"always",1,0,false},{"adaptive",2,0,false},
  {"oldgate_group",2,2,true},{"nocache_group",0,2,true},{"gate",3,0,false},
  {"first",3,3,true},{"unprotected",3,2,false},{"full",3,2,true}};
 Trial<10> run(out,n,env,methods);
 constexpr int K=125;
 int mc[K],kb[K],rank[K],counts[K]{};uint16_t mask[K]{};
 for(int k=0;k<K;k++){mc[k]=ui(g,200,600);kb[k]=ui(g,140,260);rank[k]=k;}
 // Per-server budget 2.4 MB. Distinct servers can serve each other's objects.
 for(int h=-2;h<24;h++){
   vector<Costs> prev;vector<i64> count;
   for(auto &m:run.a){prev.push_back(m.c);count.push_back(m.n);}
   vector<pair<double,int>> order;
   for(int k=0;k<K;k++)if(counts[k])order.emplace_back(-counts[k]*double(mc[k])/kb[k],k);
   sort(order.begin(),order.end());
   int used[10]{};uint16_t next[K]{};
   for(auto [score,k]:order){
     // At most one copy in initial pass. Demand-weighted second copies on distinct sites.
     for(int t=0;t<10;t++){
       int v=(k+t)%10;
       if(used[v]+kb[k]<=2400){used[v]+=kb[k];next[k]|=1u<<v;break;}
     }
   }
   for(auto [score,k]:order)for(int t=1;t<10&&bits(next[k])<2;t++){
     int v=(k+t)%10;
     if(used[v]+kb[k]<=2400&&!(next[k]&(1u<<v))){used[v]+=kb[k];next[k]|=1u<<v;}
   }
   i64 writes=0;
   for(int k=0;k<K;k++){writes+=bits(next[k]&~mask[k])*kb[k];mask[k]=next[k];counts[k]=0;}
   if(h>=0)for(auto&m:run.a)m.extra.write+=writes;
   for(int v=0;v<10;v++)assert(used[v]<=2400);
   if(stress)for(int i=0;i<int(run.s.size());i++){
     auto &m=run.s[i];if(!m.config.query)continue;
     run.flows[i].advance(m,(h+2)*24*SECOND-1,run.stride,run.collect(i));
     // Explicit conservative sensitivity: one shared 1 Gbps ingress for all refreshes.
     m.available=max(m.available,(h+2)*24*SECOND)+writes*8;
   }
   for(int cluster=0;cluster<5;cluster++)for(int i=0;i<((h==8||h==16)?6:1);i++){
     int j=25*cluster;swap(rank[j+ui(shift,0,4)],rank[j+ui(shift,5,24)]);
   }
   int p=pct<0?(h>=8&&h<16?20:80):pct;
   for(int w=0;w<12;w++){
    int index=(h+2)*12+w;
    int pieces=stream?10:1;
    int size=ext?max(0,int(round(14*(h<0?1:curve.hh[h])))):20;
    vector<Jobs> groups(pieces);
    for(int j=0;j<size;j++){
     int part=ui(arrivals,0,pieces-1);
     Job x{};x.at=index*2*SECOND+part*(2*SECOND/pieces);
     int cls=ui(qgen,0,4);x.app=ui(qgen,0,4);x.dst=(cls+x.app)%10;
     x.n=ui(qgen,6,10);array<bool,25> taken{};
     for(int z=0;z<x.n;z++){
       int pos;
       do{pos=min(24,int(pow(26.,ur(qgen)))-1);}while(taken[pos]);
       taken[pos]=true;int k=rank[cls*25+pos];bool stable=ui(qgen,1,100)<=p;
       int key=stable?k:(index+1)*K+k;
       if(stable)counts[k]++;
       x.b[z]={key,mc[k],kb[k],uint16_t(stable?mask[k]:0),ur(probes)<.025};
       x.mc+=mc[k];
     }
     int tier=ui(qgen,0,2);x.due=x.at+n.cpu(x.mc,x.dst)*(11+4*tier)/10;
     groups[part].push_back(x);
    }
    for(auto&batch:groups)if(!batch.empty()){
      for(auto &x:batch){
        mix(run.hash,x.at);mix(run.hash,x.due);mix(run.hash,x.dst);mix(run.hash,x.app);
        for(int i=0;i<x.n;i++){auto&b=x.b[i];mix(run.hash,b.key);mix(run.hash,b.cached);mix(run.hash,b.mc);mix(run.hash,b.kb);mix(run.hash,b.probe);}
      }
      run.dispatch(batch,batch.front().at,2*SECOND/pieces,h>=0);
    }
   }
   if(h>=0)for(int i=0;i<int(methods.size());i++){
     auto &m=run.a[i];auto &c=m.c;auto &v=prev[i];
     out.hour<<seed<<","<<env<<","<<h<<","<<methods[i].label<<","<<m.n-count[i]<<","<<c.on-v.on<<","<<(c.look-v.look)/25<<","<<c.hits-v.hits<<","<<c.joins-v.joins<<","<<c.opens-v.opens<<","<<c.tx-v.tx<<"\n";
   }
 }
 run.finish();
}
int main(int argc,char **argv){
 assert(argc>=4);Output out(stoi(argv[1]),argv[2]);string what=argv[3];
 if(what=="A")for(bool z:{false,true})for(int speed:{10,1000})for(bool mixed:{false,true})road(out,z,speed,mixed);
 if(what=="B")timescale(out,argc>=5?stoi(argv[4]):48);
 if(what=="H"){
  hybrid(out,"normal",1000,80,false,false);
  hybrid(out,"low",1000,20,false,false);
  hybrid(out,"balanced",30,80,false,false);
  hybrid(out,"slow",10,80,false,false);
  hybrid(out,"switch",10,-1,false,false);
  hybrid(out,"stream",10,-1,true,false);
  hybrid(out,"charged",10,-1,false,false,true);
  hybrid(out,"mid_charged",30,-1,false,false,true);
  hybrid(out,"fast_stream",1000,-1,true,false);
 }
 if(what=="X")for(int speed:{10,1000})hybrid(out,"external_"+to_string(speed),speed,-1,true,true);
 out.table.close();out.pairs.close();out.hour.close();assert(out.table&&out.pairs&&out.hour);
}
