#include "policy.hpp"
#include <chrono>
#include <iostream>
#include <iomanip>
#include <queue>
#include <random>
#include <set>
#include <sstream>
using namespace top9;
using namespace std;
using Wall=chrono::steady_clock;
static Time ns(Wall::time_point t){return chrono::duration_cast<chrono::nanoseconds>(Wall::now()-t).count();}
static constexpr Time sec=1000000,step=400000,frame=6*sec,warm=2*frame;
static constexpr int cap=3600000,perframe=3600000;
struct Input{
    Config cfg;
    int seed,bw,rate,share,input,tier,ticks;
    uint64_t fingerprint=173;
    vector<vector<Job>> batches;
    Input(int seed,int bw,int rate,int share,int input,int tier,int frames):seed(seed),bw(bw),rate(rate),share(share),input(input),tier(tier),ticks((frames+2)*15){
        cfg.mbps=bw;cfg.prop=15000;
        mt19937 r(seed),ver(seed+78951),sz(seed+361);
        auto hash=[&](uint64_t k){fingerprint=(fingerprint^k)*1099511628211ULL;};
        for(int i=0;i<cfg.n;i++){cfg.ratio[i]=5000000/(3000+int(r()%4501));hash(cfg.ratio[i]);}
        int unique=2000000;
        for(int tick=0;tick<ticks;tick++){
            int count=rate;
            if(rate==0)count=(tick%5==0?12:2);
            if(rate<0)count=tick%5==0?-5*rate:0;
            vector<Job> batch;
            for(int j=0;j<count;j++){
                Job a;int cls=r()%5,app=r()%5;a.dst=cls+app;
                int k=6+r()%5;set<int> seen;
                Time own=0;hash(tick);hash(a.dst);hash(k);
                for(int u=0;u<k;u++){
                    int v;
                    do{v=min(24,int(pow(26.,double(r())/4294967296.))-1);}while(seen.count(v));
                    seen.insert(v);
                    int key=25*cls+(v+int(tick/60)*3)%25;
                    mt19937 value(seed*137+key);
                    Time mc=200+value()%401;int size=140+value()%121;
                    if(share==-1)key+=125*(tick/5);
                    else if(int(ver()%100)>=share)key=unique++;
                    Block b{key,mc*200,input*1000,size*1000,0};
                    own+=cfg.work(b,a.dst);
                    a.blocks.push_back(b);hash(key);hash(mc);hash(size);hash(input);
                }
                a.due=tick*step+own*(11+4*int(r()%3)+tier)/10;
                hash(a.due);batch.push_back(a);
            }
            batches.push_back(std::move(batch));
        }
    }
};
struct Record{Time expire,stamp;int bytes;};
struct Fill{Time at;int dst,key,size;bool slow;
 bool operator<(const Fill&x)const{return tie(at,dst,key,slow)>tie(x.at,x.dst,x.key,x.slow);}
};
struct Cache {
    map<int,Record> store;
    map<int,int> recent,history;
    int used=0,credit=perframe;
};
struct Meter{
    Time n=0,all=0,good=0,rejected=0,cpu=0,extra=0,query=0,up=0,down=0,bg=0,written=0,ind=0,blocks=0;
    Time slow=0,hit=0,join=0,trial=0,branches=0,groups=0,batches=0,plan=0,skipped=0,late=0;
    Time siten[32]{},sitegood[32]{};
    vector<Time> delays,dec;
    string flags;
};
struct Runner{
    const Input& x;
    string arm;
    Config c;
    State s;
    Cache cc[32];
    priority_queue<Fill> events;
    Time boundary=frame;
    Meter m;
    bool cache,gate,slow;
    string name;
    Runner(const Input&x,string label):x(x),arm(label),c(x.cfg),s(c.n){
        cache=label.find("_off")==string::npos;slow=label.find("_fast")==string::npos;
        gate=label.find("_keep")==string::npos;
        c.append=label.find("_tail")!=string::npos;
        name=label.substr(0,label.find('_'));
    }
    void insert(Fill e){
        auto&a=cc[e.dst];int k=e.key;
        if(!e.slow){
            a.recent[k]++;
            if(++a.history[k]<2)return;
        }
        if(a.store.count(k)){a.store.at(k).stamp=e.at;return;}
        if(!e.slow&&a.credit<e.size)return;
        if(!e.slow)a.credit-=e.size;
        while(a.used+e.size>cap){
            auto it=min_element(a.store.begin(),a.store.end(),[](auto&u,auto&v){return u.second.stamp<v.second.stamp;});
            assert(it!=a.store.end());a.used-=it->second.bytes;a.store.erase(it);
        }
        a.store[k]={e.at+4*frame,e.at,e.size};a.used+=e.size;m.written+=e.size;
        assert(a.used<=cap);
    }
    void expire(Time t){
        for(int d=0;d<c.n;d++)for(auto i=cc[d].store.begin();i!=cc[d].store.end();){
            if(i->second.expire<=t){cc[d].used-=i->second.bytes;i=cc[d].store.erase(i);}else ++i;
        }
    }
    void refresh(Time t){
        for(int d=0;d<c.n;d++){
            Cache&a=cc[d];a.credit=perframe;
            if(slow){
                int v=-1,k=-1,bytes=0;double score=0;
                for(auto r:a.recent)if(!a.store.count(r.first)&&a.history.at(r.first)>r.second){
                    for(int u=0;u<c.n;u++){
                        auto i=cc[u].store.find(r.first);
                        if(i==cc[u].store.end())continue;
                        auto b=i->second.bytes;double x=double(r.second)/b;
                        if(x>score){score=x;v=u;k=r.first;bytes=b;}
                    }
                }
                if(v>=0&&bytes<=288000){
                    Time w=c.wire(bytes),p=s.pair_gap(v,d,t,w,c);
                    if(p+w<=t+120000){
                        s.res[3*v+2].add(p,w);s.res[3*d+1].add(p,w);
                        m.bg+=bytes;m.slow++;a.credit-=bytes;
                        events.push({p+w+c.prop,d,k,bytes,true});
                    }
                }
            }
            a.recent.clear();
        }
    }
    void advance(Time t){
        if(!cache)return;
        while(boundary<=t||(!events.empty()&&events.top().at<=t)){
            if(!events.empty()&&events.top().at<boundary&&events.top().at<=t){
                auto e=events.top();events.pop();
                auto&z=cc[e.dst];auto i=z.store.find(e.key);
                if(i!=z.store.end()&&i->second.expire<=e.at){z.used-=i->second.bytes;z.store.erase(i);}
                insert(e);
            }else if(boundary<=t){expire(boundary);refresh(boundary);boundary+=frame;}
            else break;
        }
        expire(t);
    }
    void run(const vector<Time>& lag={},int mult=0){
        Time controller=0;
        for(int tick=0;tick<x.ticks;tick++){
            Time at=tick*step;
            auto jobs=x.batches[tick];
            if(jobs.empty())continue;
            auto start=Wall::now();
            controller=max(at,controller)+(lag.empty()?0:(lag.at(m.batches)*mult+999)/1000);
            Time now=controller,ready=now;
            s.expire(now);advance(now);
            for(auto&j:jobs)for(auto&b:j.blocks){
                ++m.blocks;m.ind+=b.cpu;
                if(!cache)continue;
                Time w=(1000LL*c.ratio[j.dst]+999)/1000;
                auto&cpu=s.res[3*j.dst];Time q=cpu.gap(now,w,c.append);
                if(q+w>min(now+40000,j.due)){++m.skipped;continue;}
                cpu.add(q,w);m.query+=1000;
                ready=max(ready,q+w);
                // An object leased by this batch must survive the lookup window.
                for(int v=0;v<c.n;v++){
                    auto z=cc[v].store.find(b.key);
                    if(z!=cc[v].store.end()&&z->second.expire>=now+40000)b.mask|=(1u<<v);
                }
            }
            advance(ready);
            auto stamp=Wall::now();
            Planner planner(jobs,c,s,ready,gate,name);
            auto p=planner.solve();m.plan+=ns(stamp);
            s=std::move(p.state);
            auto&a=p.stats;
            m.cpu+=a.base;m.extra+=a.extra;m.up+=a.up;m.down+=a.down;m.hit+=a.hits;m.join+=a.joins;
            m.trial+=p.trials;m.groups+=p.groupCalls;m.branches+=p.branches;m.batches++;
            assert(s.used*5<=s.budget&&s.used==m.extra&&s.budget==m.ind);
            for(int i=0;i<int(jobs.size());i++){
                auto&j=jobs[i];auto fin=p.finish[i];m.all++;
                if(fin!=INF&&cache)for(auto&b:j.blocks)events.push({fin,j.dst,b.key,b.out_bytes,false});
                if(at<warm)continue;
                m.n++;m.siten[j.dst]++;m.rejected+=fin==INF;
                bool ok=fin<=j.due;if(ok){m.good++;m.sitegood[j.dst]++;}
                m.flags+=(ok?'1':fin==INF?'x':'0');
                if(fin!=INF){assert(fin>=ready);m.delays.push_back(fin-at);}
            }
            m.dec.push_back(ns(start));m.late+=m.dec.back()>step*1000;
        }
        assert(m.flags.size()==size_t(m.n)&&m.ind>=m.cpu+m.extra);
        assert(!gate||m.n==m.good+m.rejected);
    }
    void print(int lag=0){
        auto q=[&](vector<Time> a,int v){if(!a.size())return Time(-1);sort(a.begin(),a.end());return a[a.size()*v/100];};
        double sum=0,ss=0,low=1;int alive=0;
        for(int i=0;i<c.n;i++)if(m.siten[i]){
            double z=double(m.sitegood[i])/m.siten[i];sum+=z;ss+=z*z;alive++;low=min(low,z);
        }
        cout<<x.seed<<","<<x.bw<<","<<x.rate<<","<<x.share<<","<<x.input<<","<<x.tier<<","<<x.ticks<<","<<x.fingerprint<<","<<arm<<","<<lag<<","
            <<m.n<<","<<m.all<<","<<m.good<<","<<m.rejected<<","<<m.ind<<","<<m.cpu<<","<<m.extra<<","<<m.query<<","<<m.up<<","<<m.down<<","<<m.bg<<","<<m.written<<","<<m.slow<<","<<m.hit<<","<<m.join<<","<<m.blocks<<","<<m.trial<<","<<m.groups<<","<<m.branches<<","<<m.batches<<","<<m.plan<<","<<q(m.dec,50)<<","<<q(m.dec,99)<<","<<m.late<<","<<q(m.delays,95)<<","<<(ss?sum*sum/(alive*ss):0)<<","<<low<<","<<m.flags<<"\n";
    }
};
int main(int argc,char**argv){
    assert(argc>=10);
    cout<<setprecision(12)<<"seed,bw,rate,share,input,tier,ticks,hash,arm,lag,n,all,good,rejected,ind,base,extra,lookup,up,down,bg,write,slow,hits,joins,blocks,tests,groups,ports,batches,plan_ns,d50,d99,late,p95_us,jain,worst,flags\n";
    Input x(atoi(argv[1]),atoi(argv[2]),atoi(argv[3]),atoi(argv[4]),atoi(argv[5]),atoi(argv[6]),atoi(argv[7]));
    int lag=atoi(argv[8]);
    for(int i=9;i<argc;i++){
        Runner a(x,argv[i]);a.run();a.print();
        if(lag){Runner b(x,argv[i]);b.run(a.m.dec,lag);b.print(lag);}
    }
}
