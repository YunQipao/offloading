// Independent implementation of CoRe-S and VaRe-C (Zhu et al., Alg. 1, 2).
#pragma once
#include "demand.hpp"
#include <filesystem>
#include <map>
#include <bitset>
#ifdef NDEBUG
#error "Zhu replay requires assertions enabled"
#endif
namespace zhu {
constexpr int N=30, D=500, J=50;
using Load=array<i64,N>;
struct Job {
    int src=0,app=0,n=0,mc=0;
    i64 at=0,due=0;
    array<int,10> key{};
};
struct Input {
    int seed,z;
    u64 hash=1469598103934665603ULL;
    array<int,D> kb,mc;
    vector<Job> q;
    Input(int s,int alpha,bool mixed):seed(s),z(alpha){
        RNG g(1357902+s),d(2968701+s);
        for(int k=0;k<D;k++){
            int mb=ui(g,3,6);kb[k]=mb*1000;mc[k]=mb*8*ui(g,400,450);
        }
        ifstream f("runs/A/private/a_"+to_string(s)+"_"+to_string(alpha)+".bin",ios::binary);
        if(!f)throw runtime_error("missing A input");
        for(int j=0;j<5000;j++){
            array<int32_t,24> r;f.read((char*)r.data(),sizeof(r));assert(f.good());
            Job x;x.at=i64(j/50)*30*SECOND;x.app=r[2];x.src=(r[1]+x.app)%N;x.n=r[3];
            assert(r[1]>=0&&r[1]<20&&x.n>=6&&x.n<=10);
            mix(hash,x.at);mix(hash,x.src);mix(hash,x.app);
            for(int i=0;i<x.n;i++){
                int k=x.key[i]=r[1]*25+r[i+4];
                assert(k>=0&&k<D);x.mc+=mc[k];
                mix(hash,k+2);mix(hash,mc[k]);mix(hash,kb[k]);
            }
            int scale=mixed?11+4*ui(d,0,2):15;
            x.due=x.at+i64(x.mc)*100*scale/10;mix(hash,x.due);
            q.push_back(x);
        }
    }
};
struct Item{int id,kb;double value;};
struct Knapsack {
    i64 calls=0,scaled=0,hitems=0;
    vector<int> solve(vector<Item> pool,int cap,double eps=.1){
        ++calls;
        assert(eps>0 && eps<1./3);
        pool.erase(remove_if(pool.begin(),pool.end(),[&](auto x){return x.kb>cap;}),pool.end());
        stable_sort(pool.begin(),pool.end(),[](auto a,auto b){return a.value*b.kb>b.value*a.kb;});
        double vhat=0;int bytes=0;vector<int> out;
        for(auto x:pool){
            assert(x.kb>0&&x.value>=0&&isfinite(x.value));
            vhat+=x.value*.5;bytes+=x.kb;
            if(bytes>cap)break;
            out.push_back(x.id);
        }
        if(bytes<=cap||vhat==0)return out;
        // First over-capacity item is included in the value bound.
        const double delta=eps*eps*vhat;
        const int vmax=int(floor(2*vhat/delta+1e-8));
        vector<Item> high,low;for(auto x:pool)(x.value>eps*vhat?high:low).push_back(x);
        assert(high.size()<=64);++scaled;hitems+=high.size();
        struct State{int kb;uint64_t chosen;double trueValue;};
        vector<State> states(vmax+1,{cap+1,0,0});states[0].kb=0;
        int last=0;
        // Descending 0-1 value DP. Each finite state stores the lightest set
        // with this exact discretized score. All states examined for completion.
        for(int i=0;i<int(high.size());i++){
            auto x=high[i];int score=int(floor(x.value/delta+1e-9));
            assert(score>0);
            for(int v=min(last,vmax-score);v>=0;v--){
                auto a=states[v];int b=a.kb+x.kb;
                if(b>cap)continue;
                auto &r=states[v+score];double val=a.trueValue+x.value;
                if(b<r.kb||(b==r.kb&&val>r.trueValue))r={b,a.chosen|(1ULL<<i),val};
            }
            last=min(vmax,last+score);
        }
        double best=-1;int pick=0,cut=0;
        for(int v=0;v<=last;v++){
            int b=states[v].kb;if(b>cap)continue;
            double val=states[v].trueValue;
            int k=0;
            while(k<int(low.size())&&b+low[k].kb<=cap){
                b+=low[k].kb;val+=low[k].value;k++;
            }
            if(val>best){best=val;pick=v;cut=k;}
        }
        out.clear();
        for(int i=0;i<int(high.size());i++)if(states[pick].chosen>>i&1U)out.push_back(high[i].id);
        for(int i=0;i<cut;i++)out.push_back(low[i].id);
        return out;
    }
};
struct Reservation{int j,k,m; i64 end;};
struct Plan {
    vector<Reservation> ops;
    vector<int> order;
    array<i64,J> done{};
};
struct Scheduler {
    const Input &in;
    explicit Scheduler(const Input&x):in(x){}
    Plan schedule(const Job *q,Load &cpu,i64 now,bool native,
                  const bitset<D>&available,bool merge,bool rg) const {
        Plan p;
        // Virtual LPT and actual bin assignments use the same duration model.
        array<i64,D> cost{},wire{},result{};
        for(int k=0;k<D;k++){
            cost[k]=100LL*in.mc[k]+(native?336:0); // 1 kB at 420 cycles/bit, 10 GHz

            wire[k]=native?(in.kb[k]+1)*8LL:0LL;
        }
        for(auto &t:cpu)t=max(t,now);
        auto finish=[&](i64 t,int j,int k,int v){
            return max(t,now+(q[j].src==v?0:wire[k]))+cost[k];
        };
        array<array<int,10>,J> keys{};
        for(int j=0;j<J;j++){
            copy_n(q[j].key.begin(),q[j].n,keys[j].begin());
            stable_sort(keys[j].begin(),keys[j].begin()+q[j].n,[&](int a,int b){return cost[a]>cost[b];});
            p.done[j]=now;
        }
        if(rg){
            vector<pair<int,int>> todo;
            for(int j=0;j<J;j++){
                p.order.push_back(j);
                for(int i=0;i<q[j].n;i++){
                    int k=keys[j][i];if(!available[k])todo.emplace_back(j,k);
                }
            }
            stable_sort(todo.begin(),todo.end(),[&](auto a,auto b){return cost[a.second]>cost[b.second];});
            for(auto [j,k]:todo){
                int m=int(min_element(cpu.begin(),cpu.end())-cpu.begin());
                cpu[m]=finish(cpu[m],j,k,m);
                p.done[j]=max(p.done[j],cpu[m]);p.ops.push_back({j,k,m,cpu[m]});
            }
            return p;
        }
        bitset<J> scheduled;
        for(int step=0;step<J;step++){
            int next=-1;i64 horizon=numeric_limits<i64>::max();
            for(int j=0;j<J;j++)if(!scheduled[j]){
                Load trial=cpu;i64 last=now;
                for(int i=0;i<q[j].n;i++){
                    int k=keys[j][i];
                    if(merge&&result[k])continue;
                    int m=int(min_element(trial.begin(),trial.end())-trial.begin());
                    trial[m]=finish(trial[m],j,k,m);last=max(last,trial[m]);
                    if(last>=horizon)break; // nondecreasing makespan
                }
                if(last<horizon){horizon=last;next=j;}
            }
            assert(next>=0);
            int j=next;scheduled.set(j);p.order.push_back(j);
            // A missing block always takes at least 0.96 s; the assumed
            // per-task retrieval + merge bound is 0.003 s, so the test in
            // Algorithm 1 always passes when that task has remaining blocks.
            for(int i=0;i<q[j].n;i++){
                int k=keys[j][i];
                if(available[k])continue;
                if(merge&&result[k]){
                    p.done[j]=max(p.done[j],result[k]);continue;
                }
                int m=-1,least=0;
                for(int v=0;v<N;v++){
                    if(cpu[v]<cpu[least])least=v;
                    if((m<0||cpu[v]>cpu[m])&&finish(cpu[v],j,k,v)<=horizon)m=v;
                }
                if(m<0)m=least;
                cpu[m]=finish(cpu[m],j,k,m);horizon=max(horizon,cpu[m]);
                p.done[j]=max(p.done[j],cpu[m]);p.ops.push_back({j,k,m,cpu[m]});
                result[k]=cpu[m];
            }
        }
        return p;
    }
};
}
