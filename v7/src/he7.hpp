#pragma once
#include "common.hpp"
#include "he_small.hpp"
#include <deque>
#include <map>
#include <set>

// He et al. Prop. he_small.hpp uses the existing optimizer, with 12 samples.
// Only the event projection, sampling and common storage interface are new.
struct He7 : Common {
    static_assert(he::N==10 && he::A==5 && he::T==12);
    static constexpr i64 slot_us=2*SECOND;
    struct Meta { int kb=0,mc=0,count=0; };
    map<int,Meta> known;
    array<set<int>,10> target;
    array<he::AN,he::T> recent{};
    he::AN window{},current{};
    he::Frame samples{};
    he::Slots history{};
    he::R rate{};
    he::Solution plan{};
    he::Hit expected{};
    BEnv model{};
    he::Prob p;
    vector<int> keys;
    RNG random;
    bool direct_return=false; // diagnostic, leave Prop decisions intact
    i64 slots=0,workDone=0,purchased=0,complete=0;
    static int kind(int key){ assert(key>=0);return key%125/25; }

    explicit He7(const Net& n,int seed,int cap):Common(n,seed,cap),random(3305000ULL+seed){
        model.seed=seed;
        model.work.fill(400);
        for(int v=0;v<10;v++){
            model.space[v]=CAPACITY;
            model.mhz[v]=n.mhz[v];model.prop[v]=n.prop[v];
        }
    }
    he::Mask physical(){
        he::Mask x(keys.size());
        for(int i=0;i<int(keys.size());i++){
            int k=keys[i];
            for(int v=0;v<10;v++)if(has(v,k))x[i]|=1u<<v;
        }
        return x;
    }
    void placement(){
        keys.clear();
        set<int> present;
        for(int v=0;v<10;v++)for(auto &a:cache[v])present.insert(a.first);
        he::AV mc{},cnt{};
        for(const auto &a:known){
            auto &x=a.second;
            if(x.count||present.count(a.first))keys.push_back(a.first);
            int c=kind(a.first);
            cnt[c]+=x.count;mc[c]+=x.mc*x.count;
        }
        for(int c=0;c<5;c++)if(cnt[c])model.work[c]=int(lround(mc[c]/cnt[c]));
        model.total=int(keys.size());model.cls.resize(keys.size());model.size.resize(keys.size());
        p.resize(keys.size());
        for(int i=0;i<model.total;i++){
            auto &x=known.at(keys[i]);
            int a=model.cls[i]=kind(keys[i]);
            model.size[i]=x.kb;p[i]=x.count/max(1.,cnt[a]);x.count=0;
        }
        he::Mask x=physical();
        if(slots==he::T){
            // Cold start, as in the earlier standalone He implementation.
            vector<pair<double,int>> rank;
            for(int i=0;i<model.total;i++)if(p[i]>0)
                rank.emplace_back(-p[i]*model.work[model.cls[i]]/model.size[i],i);
            sort(rank.begin(),rank.end());
            int bytes=0;
            for(auto [cost,i]:rank){
                bytes+=model.size[i];
                if(bytes>CAPACITY)break;
                x[i]=(1u<<10)-1;
            }
        }else{
            auto r=he::update(samples,p,x,history);
            stats.he_am+=r.am;stats.he_moves+=r.accepted;
            assert(r.final<=r.first+1e-8);
        }
        he::valid(x);
        for(int v=0;v<10;v++){
            target[v].clear();
            for(int i=0;i<model.total;i++)if(x[i]&(1u<<v))target[v].insert(keys[i]);
        }
    }
    void install(i64 t){
        for(int v=0;v<10;v++){
            if(busy(v))continue; // settle previous commitments first
            vector<int> evict;
            for(auto &x:cache[v])if(!target[v].count(x.first))evict.push_back(x.first);
            for(int k:evict)drop(v,k);
            // A fixed target may expire during a frame. Reacquisition uses
            // the same network, storage and write credits as the initial fill.
            vector<pair<double,int>> requests;
            for(int i=0;i<model.total;i++){
                int k=keys[i];
                if(target[v].count(k)&&!has(v,k))
                    requests.emplace_back(-p[i]*model.work[model.cls[i]]/model.size[i],k);
            }
            sort(requests.begin(),requests.end());
            for(auto [score,k]:requests)fetch(v,k,known.at(k).kb,t);
        }
    }
    void slot(i64 t){
        assert(t==slots*slot_us);
        he::env=&model;
        int l=slots%he::T;
        if(slots){
            int prior=(slots-1)%he::T;
            for(int i=0;i<he::K;i++)window[i]+=current[i]-recent[prior][i];
            recent[prior]=current;current.fill(0);
            if(l==0)placement();
            install(t);
        }
        // One prior slot with one request in each cell. Actual arrivals of
        // this slot are never used to construct its own rate or placement.
        rate={};
        for(int i=0;i<he::K;i++){
            rate.r[i]=(window[i]+1.)/(2.*(min<i64>(slots,he::T)+1));
            rate.sum[i/10]+=rate.r[i];
        }
        samples[l]=rate;
        expected=he::hit(physical(),p);
        he::Count c;
        if(he::pgd(rate,expected,plan,c)>=he::INF){
            ++stats.he_unstable;
            for(int i=0;i<he::K;i++)
                plan.y[i]=expected.any[i/10]*model.work[i/10]>he::ws;
        }
        stats.he_steps+=c.steps;
        for(int v=0;v<10;v++){
            double sum=0;
            for(int a=0;a<5;a++){
                int i=a*10+v;
                assert(plan.f[i]>0 && plan.lam[i]>=0);sum+=plan.f[i];
            }
            assert(fabs(sum-1)<1e-6);
        }
        for(int a=0;a<5;a++){
            double sum=0;
            for(int v=0;v<10;v++)sum+=plan.lam[a*10+v];
            assert(fabs(sum-1)<1e-6);
        }
        history[l]=plan;slots++;
    }
    int route(int d,int a){
        int i=a*10+d;
        double u=ur(random),stay=plan.lam[i]*rate.sum[a]/rate.r[i];
        if(u<stay)return d;
        double w=0;
        auto surplus=[&](int v){return plan.lam[a*10+v]-rate.r[a*10+v]/rate.sum[a];};
        for(int v=0;v<10;v++)w+=max(0.,surplus(v));
        if(w<=1e-14)return d;
        double pick=(u-stay)/(1-stay)*w;
        int last=-1;
        for(int v=0;v<10;v++)if(surplus(v)>0){
            last=v;pick-=surplus(v);if(pick<=0)return v;
        }
        assert(last>=0);return last;
    }
    struct Piece{int j=-1,b=0;double tag=0;bool search=false;};
    struct Server{
        array<deque<Piece>,5> q;
        he::AV tail{};
        double clock=0;
        Piece pending;
        int best=-1;
        void push(int a,Piece x,double charge){
            x.tag=tail[a]=max(clock,tail[a])+charge;
            q[a].push_back(x);
            if(best<0||q[a].front().tag<q[best].front().tag)best=a;
        }
        Piece pop(){
            auto x=q[best].front();q[best].pop_front();clock=x.tag;
            best=-1;
            for(int a=0;a<5;a++)if(!q[a].empty()&&(best<0||q[a].front().tag<q[best].front().tag))best=a;
            return x;
        }
    };
    array<Server,10> workers;
    Jobs input;
    vector<int> left;
    vector<i64> finished;
    void serve(i64 stop){
        for(;;){
            int v=-1;i64 t=stop;
            for(int n=0;n<10;n++)if(cpu[n]<t&&(workers[n].best>=0||workers[n].pending.j>=0)){
                v=n;t=cpu[n];
            }
            if(v<0)return;
            advance(t);
            auto &w=workers[v];
            Piece x=w.pending;
            if(x.j<0){
                x=w.pop();
                if(x.search){
                    compute(v,t,25);stats.queries++;purchased++;
                    w.pending=x;
                    continue;
                }
            }else w.pending={};
            const Job &j=input[x.j];
            assert(t>=j.at);
            auto &b=j.b[x.b];
            int source=-1;
            if(x.search){
                // Masks are observed only after the paid lookup finishes.
                if(has(v,b.key))source=v;
                else for(int n=0;n<10;n++)if(has(n,b.key)){source=n;break;}
            }
            i64 at;
            if(source>=0){
                stats.hits++;
                at=direct_return?send(source,j.dst,t,b.kb):(source==v?t:send(source,v,t,b.kb));
            }else{
                stats.base_mc+=b.mc;workDone+=b.mc;
                at=compute(v,t,b.mc);
            }
            if(j.dst!=v&&!(source>=0&&direct_return))at=send(v,j.dst,at,b.kb);
            finished[x.j]=max(finished[x.j],at);
            assert(left[x.j]>0);left[x.j]--;complete++;
        }
    }
    void batch(const Jobs &jobs,i64 t,i64 /*step*/){
        serve(t);advance(t);
        if(t%slot_us==0)slot(t);
        for(auto &j:jobs){
            assert(j.at==t);
            int id=int(input.size());
            input.push_back(j);left.push_back(j.n);finished.push_back(t);
            for(int b=0;b<j.n;b++){
                const auto &x=j.b[b];int a=kind(x.key),v=route(j.dst,a),i=a*10+v;
                auto &m=known[x.key];
                if(!m.count&&!m.mc){m.kb=x.kb;m.mc=x.mc;}
                assert(m.kb==x.kb&&m.mc==x.mc);
                m.count++;current[a*10+j.dst]++;
                stats.offsite+=v!=j.dst;
                double charge=plan.y[i]?he::ws+(1-expected.any[a])*model.work[a]:model.work[a];
                auto &s=workers[v];
                if(s.best<0&&s.pending.j<0)cpu[v]=max(t,cpu[v]);
                s.push(a,{id,b,0,plan.y[i]},charge/plan.f[i]);
            }
        }
    }
    void drain(){
        serve(1LL<<55);advance(1LL<<55);
        i64 count=0;
        for(int i=0;i<int(input.size());i++){
            assert(left[i]==0&&finished[i]>=input[i].at);
            record(input[i],finished[i]);count+=input[i].n;
        }
        assert(count==complete&&purchased==stats.queries&&workDone==stats.base_mc);
    }
};
