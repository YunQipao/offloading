#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <vector>
#include <random>
#include <numeric>
#include <string>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <limits>
#include <stdexcept>
#include <chrono>
#include <cstdlib>
#include <tuple>
#include <set>
using namespace std;
using i64 = long long;
using u64 = uint64_t;
using RNG = std::mt19937_64;
constexpr i64 SECOND=1000000,FRAME=1800*SECOND;
inline double ur(RNG &g){return (g()>>11)*0x1.0p-53;}
inline int ui(RNG &g,int a,int b){return a+int(g()%unsigned(b-a+1));}
inline int bits(uint16_t b){return __builtin_popcount((unsigned)b);}
inline bool shock(int f){return f==17||f==33;}
inline i64 divideup(i64 x,i64 y){return (x+y-1)/y;}
inline void mix(u64 &h,u64 x){h=(h^x)*1099511628211ULL;}
struct Input {i64 stamp; int rank; uint32_t draw; int site,app;};
struct BEnv {
    int seed,total=0;
    array<int,10> mhz,space,prop;
    array<int,5> k,offset,work;
    array<double,5> zipf;
    vector<int> size,cls;
    array<double,50> rate;
    array<vector<Input>,49> frames;
    explicit BEnv(int s,int dayspan=48):seed(s){
        RNG g(6700019ULL+s),gr(7840081ULL+s),ga(2530137ULL+s),gz(7600183ULL+s);
        normal_distribution<> normal;
        array<vector<double>,5> cdf;
        for(int i=0;i<10;i++){
            mhz[i]=ui(g,2000,8000);space[i]=ui(g,1000000,4000000);prop[i]=ui(g,10000,30000);
        }
        for(int a=0;a<5;a++){
            k[a]=ui(g,10000,50000);offset[a]=total;total+=k[a];
            zipf[a]=.8+.4*ur(g); work[a]=ui(g,200,600);
            double sum=0;
            for(int j=0;j<k[a];j++){
                sum+=pow(j+1,-zipf[a]);cdf[a].push_back(sum);
                int kb=0;while(kb<=0) kb=lround(200+60*normal(g));
                size.push_back(kb);cls.push_back(a);
            }
            for(double &v:cdf[a]) v/=sum;
            cdf[a].back()=1;
        }
        const double var=log(1+.2*.2),sd=sqrt(var);
        array<double,50> z{};
        for(int i=0;i<50;i++){rate[i]=.5+ur(gr);z[i]=sd*normal(gr);}
        for(int f=1;f<=dayspan;f++){
            frames[f].reserve(105000);
            for(int l=0;l<60;l++){
                array<double,50> q{},cum{};
                double sum=0;
                for(int j=0;j<50;j++){
                    z[j]=.95*z[j]+sd*sqrt(1-.95*.95)*normal(gr);
                    q[j]=rate[j]*exp(z[j]-.5*var);
                }
                for(int j=0;j<50;j++){
                    double v=shock(f)?1.3*(.7*q[j]+.3*q[(j+45)%50]):q[j];
                    sum+=v;cum[j]=sum;
                }
                const i64 off=(f-1)*FRAME+l*30*SECOND;
                double clock=0;
                for(;;){
                    clock+=-log(1.-ur(ga))/sum;
                    if(clock>=30)break;
                    int j=lower_bound(cum.begin(),cum.end(),ur(ga)*sum)-cum.begin(),a=j%5;
                    auto &v=cdf[a];
                    int rank=lower_bound(v.begin(),v.end(),ur(gz))-v.begin();
                    frames[f].push_back({off+(i64)(clock*SECOND),rank,(uint32_t)gz(),j/5,a});
                }
            }
        }
    }
};
struct BStream {
    const BEnv& env;
    vector<int> order,freq,observed;
    vector<uint16_t> cache,baseline;
    RNG churn;
    int pct,per1000;
    i64 written=0;
    u64 fingerprint=0;
    explicit BStream(const BEnv &b,int p,int drift):env(b),order(b.total),freq(b.total),
        cache(b.total),baseline(b.total),churn(9000023ULL+b.seed),pct(p),per1000(drift){
        iota(order.begin(),order.end(),0);
        for(int a=0;a<5;a++) shuffle(order.begin()+b.offset[a],order.begin()+b.offset[a]+b.k[a],churn);
    }
    void next(int f){
        written=0;
        fingerprint=1469598103934665603ULL;
        if(f==1)return;
        for(int a=0;a<5;a++){
            int n=env.k[a],hot=n/10,o=env.offset[a];
            int rep=lround(hot*(shock(f)?.30:per1000/1000.));
            vector<int> x(hot),y(n-hot);
            iota(x.begin(),x.end(),o);iota(y.begin(),y.end(),o+hot);
            for(int j=0;j<rep;j++){
                swap(x[j],x[ui(churn,j,hot-1)]);swap(y[j],y[ui(churn,j,n-hot-1)]);
                swap(order[x[j]],order[y[j]]);
            }
        }
        vector<uint16_t> fresh(env.total);
        vector<pair<double,int>> rank;
        rank.reserve(observed.size());
        for(int key:observed){
            rank.emplace_back(-(double)freq[key]*env.work[env.cls[key]]/env.size[key],key);
            freq[key]=0;
        }
        observed.clear();sort(rank.begin(),rank.end());
        int used=0;array<int,10> usedBy{};
        for(auto r:rank){
            int key=r.second;
            used+=env.size[key];
            uint16_t v=0;
            for(int i=0;i<10;i++)if(used<=env.space[i]){
                v|=1u<<i; usedBy[i]+=env.size[key];
            }
            if(!v)break;
            fresh[key]=v;
            written+=bits(v&~cache[key])*env.size[key];
        }
        for(int i=0;i<10;i++)assert(usedBy[i]<=env.space[i]);
        cache.swap(fresh);
        if(f==5)baseline=cache;
    }
    int get(const Input &q){
        int key=(uint64_t(q.draw)*100<(uint64_t(pct)<<32))?order[env.offset[q.app]+q.rank]:-1;
        if(key>=0){
            assert(env.cls[key]==q.app);
            if(freq[key]++==0)observed.push_back(key);
        }
        mix(fingerprint,q.stamp);mix(fingerprint,q.site*5+q.app);mix(fingerprint,key+2);
        mix(fingerprint,key<0?0:cache[key]);mix(fingerprint,env.work[q.app]);
        return key;
    }
};
