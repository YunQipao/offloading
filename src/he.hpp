#pragma once
#include "demand.hpp"
// Native two-timescale model of He et al. Units: Mc, MHz, kB, seconds.
namespace he{
constexpr int A=5,N=10,K=50,T=60;
constexpr double ws=25,eta=.1,INF=1.e80;
using AN=array<double,K>;
using AV=array<double,A>;
using Mask=vector<uint16_t>;
using Prob=vector<double>;
const BEnv* env;
struct R { AN r{}; AV sum{}; };
using Frame=array<R,T>;
vector<Frame> exact_rates(const BEnv&e,int nf){
 // Replicate only the initialization draws needed to recover the cached Normal draw.
 RNG g(6700019ULL+e.seed),gr(7840081ULL+e.seed);
 normal_distribution<> dist;
 for(int i=0;i<N;i++){
   int c=ui(g,2000,8000),s=ui(g,1000000,4000000),t=ui(g,10000,30000);
   assert(c==e.mhz[i]&&s==e.space[i]&&t==e.prop[i]);
 }
 for(int a=0;a<A;a++){
   int k=ui(g,10000,50000);ur(g);ui(g,200,600);assert(k==e.k[a]);
   for(int j=0;j<k;j++){int kb=0;while(kb<=0)kb=lround(200+60*dist(g));assert(e.size[e.offset[a]+j]==kb);}
 }
 double var=log(1+.2*.2),sd=sqrt(var); AN z{};
 for(int i=0;i<K;i++){double rr=.5+ur(gr);assert(e.rate[i]==rr);z[i]=sd*dist(gr);}
 vector<Frame> rates(nf+1);
 for(int f=1;f<=nf;f++)for(auto &l:rates[f]){
   AN q{};
   for(int i=0;i<K;i++){
     z[i]=.95*z[i]+sd*sqrt(1-.95*.95)*dist(gr);
     q[i]=e.rate[i]*exp(z[i]-.5*var);
   }
   for(int i=0;i<K;i++){
     const int a=i%A,n=i/A;
     l.r[a*N+n]=shock(f)?1.3*(.7*q[i]+.3*q[(i+45)%50]):q[i];
     l.sum[a]+=l.r[a*N+n];
   }
 }
 return rates;
}
struct Hit { AV any{}; AN local{}; };
Hit hit(const Mask &mask,const Prob&p){
 Hit h;
 for(int i=0;i<env->total;i++)if(mask[i]){
  int a=env->cls[i];h.any[a]+=p[i];
  for(unsigned b=mask[i];b;b&=b-1)h.local[a*N+__builtin_ctz(b)]+=p[i];
 }
 return h;
}
struct Solution {AN lam{},f{};array<bool,K> y{};};
struct Grad{AN lam{},f{};};
struct Entry{double cost,dq,df,dh;};
inline Entry term(double w,double h,double q,double f,bool search){
 // Eq. (4),(6), exact moments of the workload mixture, including search cost.
 if(!search){
  double d=f-q*w;if(d<=0)return {INF,0,0,0};
  return {w/d,w*w/(d*d),-w/(d*d),0};
 }
 double b=ws+(1-h)*w,u=f-q*b;
 if(u<=0)return {INF,0,0,0};
 double m2=b*b+(1-h*h)*w*w;
 double z=q*m2/(2*f*u);
 return {b/f+z,m2/(2*u*u),-b/(f*f)-z*(1/f+1/u),
   -w/f-q*w*(ws+w)/(f*u)-q*w*z/u};
}
double objective(const R&r,const Hit&h,Solution&s,bool modes,Grad*g=nullptr){
 double total=0;
 for(int a=0;a<A;a++)for(int n=0;n<N;n++){
  int i=a*N+n;double w=env->work[a],dt=env->prop[n]*1e-6, c=env->mhz[n];
  double l=s.lam[i],f=s.f[i]*c,q=l*r.sum[a];
  if(f<=0||l<0)return INF;
  auto c0=term(w,h.any[a],q,f,false),c1=term(w,h.any[a],q,f,true);
  c1.cost+=(h.any[a]-h.local[i])*dt;
  if(modes)s.y[i]=c1.cost<c0.cost;
  auto d=s.y[i]?c1:c0;
  if(d.cost>=INF)return INF;
  double dx=l-r.r[i]/r.sum[a];
  total+=l*d.cost+fabs(dx)*dt;
  if(g){
   g->lam[i]=d.cost+q*d.dq+((dx>0)-(dx<0))*dt;
   g->f[i]=l*c*d.df;
  }
 }
 return total;
}
double cold(const R&r,const Hit&h,Solution&s){
 double cap=accumulate(env->mhz.begin(),env->mhz.end(),0.);
 double load=0; AV b{};
 for(int a=0;a<A;a++){
   double w=env->work[a];
   b[a]=r.sum[a]*min(w,ws+(1-h.any[a])*w);
   load+=b[a];
 }
 for(int n=0;n<N;n++)for(int a=0;a<A;a++){
   s.lam[a*N+n]=env->mhz[n]/cap;
   s.f[a*N+n]=load<cap?(b[a]+(cap-load)/A)/cap:b[a]/load;
 }
 return objective(r,h,s,true);
}
template<int D> inline void project(double *z,int step,double floor){
 double p[D];
 for(int j=0;j<D;j++)p[j]=z[j*step]-floor;
 for(int j=1;j<D;j++){
  double t=p[j];int k=j;while(k>0&&p[k-1]<t){p[k]=p[k-1];k--;}p[k]=t;
 }
 double b=1-D*floor,sum=0,cut=0;
 for(int j=0;j<D;j++){
  sum+=p[j];double u=(sum-b)/(j+1);
  if(p[j]>u)cut=u;else break;
 }
 double chk=0;
 for(int j=0;j<D;j++){z[j*step]=max(floor,z[j*step]-cut);chk+=z[j*step];}
 assert(fabs(chk-1)<1e-6);
}
struct Count{int solved=0,steps=0,reset=0;double gain=0;};
double pgd(const R&r,const Hit&h,Solution&s,Count&k,bool restart=false){
 double D=restart?INF:objective(r,h,s,true);
 if(D>=INF){D=cold(r,h,s);k.reset++;}
 if(D>=INF)return INF;
 double before=D;k.solved++;
 double theta=.05;
 for(int it=0;it<25;it++){
   Grad g;objective(r,h,s,true,&g);
   Solution d=s;
   double maxg=0;
   for(int i=0;i<K;i++){
     maxg=max(maxg,fabs(g.f[i]));
     if(s.lam[i]>0)maxg=max(maxg,fabs(g.lam[i]));
   }
   theta=min(theta,10./max(maxg,1.e-12));
   for(int i=0;i<K;i++){d.lam[i]-=theta*g.lam[i];d.f[i]-=theta*g.f[i];}
   for(int a=0;a<A;a++)project<N>(&d.lam[a*N],1,0.);
   for(int n=0;n<N;n++)project<A>(&d.f[n],N,1.e-8);
   double dot=0;
   for(int i=0;i<K;i++){d.lam[i]-=s.lam[i];d.f[i]-=s.f[i];dot+=d.lam[i]*g.lam[i]+d.f[i]*g.f[i];}
   if(dot>=-1.e-14)break;
   double u=1,next=INF;Solution cand=s;
   for(int j=0;j<50;j++,u*=.5){
     for(int i=0;i<K;i++){cand.lam[i]=s.lam[i]+u*d.lam[i];cand.f[i]=s.f[i]+u*d.f[i];}
     next=objective(r,h,cand,false);
     if(next<=D+.3*u*dot)break;
   }
   if(next>=D||next>D+.3*u*dot)break;
   next=objective(r,h,cand,true);assert(next<=D+1.e-10);
   s=cand;k.steps++;
   bool done=D-next<=.001*D;
   D=next;
   if(done)break;
   theta=min(.2,theta*u*1.6);
 }
 assert(D<=before+1.e-10);
 k.gain+=before-D;return D;
}
// Algorithm 1/2. For each application and flag "previously stored", sorting by
// size/probability once suffices for every threshold (the offset is constant).
struct Prefix {
 vector<double> ratio,mass{0},sz{0};vector<int> id;
 void push(int key,const Prob&p){
  id.push_back(key);double v=p[key];ratio.push_back(env->size[key]/v);
  mass.push_back(mass.back()+v);sz.push_back(sz.back()+env->size[key]);
 }
 int count(double cutoff)const{
   return int(lower_bound(ratio.begin(),ratio.end(),cutoff)-ratio.begin());
 }
};
struct Curve{
 // -Q'(h) in (20),(21), with sampled terms pre-factored.
 double constant=0;
 vector<double> num,den,lin;
 double benefit(double h)const{
   double ans=constant;
   for(size_t i=0;i<num.size();i++){
     double t=den[i]+lin[i]*h;ans+=num[i]/(t*t);
   }
   return ans;
 }
};
using Slots=array<Solution,T>;
struct Part{
 Prefix near[2],only[2];
 double v=0,delta=0;Curve curve;
 double solve(double price,vector<int>*out)const{
  double cost=0;
  for(int t=0;t<2;t++){
   const auto&g=near[t];
   double fee=price+(t?0:delta);
   int j=fee>0?g.count(v/fee):v>0?int(g.id.size()):0;
   cost+=g.sz[j];if(out)out->insert(out->end(),g.id.begin(),g.id.begin()+j);
  }
  double M=only[0].mass.back()+only[1].mass.back();if(!M)return cost;
  // KKT: x=1 for theta < -Q'(h), x=0 for theta > -Q'(h).
  // Find the crossing in h and round fractional remainders down.
  int q[2]={};double left=0,right=M;
  auto take=[&](double h){
    double b=curve.benefit(h);
    for(int t=0;t<2;t++){
      double fee=price+(t?0:delta);
      q[t]=fee>0?only[t].count(b/fee):b>0?int(only[t].id.size()):0;
    }
    return only[0].mass[q[0]]+only[1].mass[q[1]];
  };
  if(take(M)>=M)left=right;
  else if(take(0)<=0)return cost;
  else for(int it=0;it<32&&right-left>1.e-9;it++){
    double mid=(left+right)/2;double got=take(mid);
    if(got>=mid)left=mid;else right=mid;
  }
  // Reconstruct the weighted prefix at the upper bracket. If the
  // crossing is inside a tie, break it deterministically as in (27)-(29).
  double covered=take(right);
  while(true){
   int best=-1;double val=INF;
   for(int t=0;t<2;t++){
    const auto&g=only[t];if(q[t]>=int(g.id.size()))continue;
    double a=g.ratio[q[t]]*(price+(t?0:delta));
    if(a<val){val=a;best=t;}
   }
   if(best<0)break;
   const auto&g=only[best];
   double weight=g.mass[q[best]+1]-g.mass[q[best]];
   double frac=min(1.,max(0.,(right-covered)/weight));
   if(frac>=1-1.e-7){q[best]++;covered+=weight;continue;}
   cost+=frac*(g.sz[q[best]+1]-g.sz[q[best]]);break;
  }
  for(int t=0;t<2;t++){
    const auto&g=only[t];cost+=g.sz[q[t]];
    if(out)out->insert(out->end(),g.id.begin(),g.id.begin()+q[t]);
  }
  return cost;
 }
};
struct Candidate{
 Part a[A];
 double size(double price,vector<int>*out=nullptr)const{
   double s=0;for(const auto&x:a)s+=x.solve(price,out);return s;
 }
 bool optimize(int n,const Frame&r,const Slots&z,const Mask&x,const Mask&old,
   const Prob&p,const vector<int>&sorted,double etaPlan,vector<int>&ids){
  AV p0{};
  for(int j=0;j<A;j++)a[j].delta=etaPlan/env->space[n];
  for(int key:sorted){
    int app=env->cls[key],t=(old[key]>>n)&1;
    if(x[key]&~(1u<<n)){p0[app]+=p[key];a[app].near[t].push(key,p);}
    else a[app].only[t].push(key,p);
  }
  for(int j=0;j<A;j++){
   double w=env->work[j];
   auto&v=a[j];auto&curve=v.curve;
   for(int l=0;l<T;l++)for(int u=0;u<N;u++){
    int i=j*N+u;double rate=z[l].lam[i]*r[l].sum[j],f=z[l].f[i]*env->mhz[u];
    if(!z[l].y[i]){if(f<=rate*w)return false;continue;}
    double base=f-rate*(ws+(1-p0[j])*w);
    if(base<=0)return false;
    double weight=z[l].lam[i]/T;if(weight==0)continue;
    double dt=env->prop[u]*1.e-6;
    if(u==n)v.v+=weight*dt;else curve.constant-=weight*dt;
    curve.constant+=weight*w/f;
    if(rate){
     curve.den.push_back(base);curve.lin.push_back(rate*w);
     curve.num.push_back(weight*rate*w*((ws+w)*f-rate*.5*(ws*ws+2*ws*w))/f);
    }
   }
  }
  double lo=0,hi=1.e-12;
  if(size(0)>env->space[n]){
    while(size(hi)>env->space[n])hi*=2;
    while(hi-lo>1.e-13){
      double m=(hi+lo)*.5;
      if(size(m)>env->space[n])lo=m;else hi=m;
    }
  }else hi=0;
  double used=size(hi,&ids);
  assert(used<=env->space[n]+1.e-5);
  return true;
 }
};
struct Delta{double u=0; i64 writes=0;};
Delta updates(const Mask&x,const Mask&old){
 Delta d;
 for(int k=0;k<env->total;k++)for(unsigned b=x[k]&~old[k];b;b&=b-1){
    int n=__builtin_ctz(b);d.u+=double(env->size[k])/env->space[n];d.writes+=env->size[k];
 }
 return d;
}
void valid(const Mask&x){
 array<int,N>used{};
 for(int k=0;k<env->total;k++)for(unsigned b=x[k];b;b&=b-1)used[__builtin_ctz(b)]+=env->size[k];
 for(int n=0;n<N;n++)assert(used[n]<=env->space[n]);
}
struct Report{int am=0,proposed=0,accepted=0,unstable=0;double first=0,final=0;};
Report update(const Frame&r,const Prob&p,Mask&x,Slots&s){
 const Mask old=x;
 Report rep;
 vector<int> sorted;
 for(int k=0;k<env->total;k++)if(p[k]>0)sorted.push_back(k);
 sort(sorted.begin(),sorted.end(),[&](int i,int j){
    double v=env->size[i]/p[i],u=env->size[j]/p[j];
    return v==u?i<j:v<u;
 });
 Hit h=hit(x,p);double last=INF;
 for(int iter=0;iter<3;iter++){
  Count c;double d=0;
  for(int l=0;l<T;l++)d+=pgd(r[l],h,s[l],c);
  if(d>=INF){rep.unstable++;break;}
  rep.am++;
  d=d/T+eta*updates(x,old).u;
  if(iter==0)rep.first=d;else assert(d<=last+1e-8);
  for(int n=0;n<N;n++){
    Candidate cand;vector<int> ids;
    if(!cand.optimize(n,r,s,x,old,p,sorted,eta,ids)){rep.unstable++;continue;}
    rep.proposed++;
    Mask y=x;
    for(auto&m:y)m&=~(1u<<n);
    for(int k:ids)y[k]|=(1u<<n);
    if(x==y)continue;
    Hit hh=hit(y,p);
    Slots q=s;double dd=0;
    for(int l=0;l<T;l++)dd+=objective(r[l],hh,q[l],true);
    dd=dd/T+eta*updates(y,old).u;
    if(dd<d-1.e-12){
      rep.accepted++;d=dd;h=hh;x.swap(y);s=q;
    }
  }
  rep.final=d;
  if(last-d<=.001*last)break;
  last=d;
 }
 valid(x);
 assert(rep.final<=rep.first+1.e-8);return rep;
}
}
