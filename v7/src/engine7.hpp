
#pragma once
// Frozen v6 Confirm/Stress controller with a common TTL and write meter.
#include "common.hpp"
#include "flow.hpp"
#include "adaptive.hpp"
#include <queue>
namespace seven {
constexpr int storage=3600,chunk=32;
constexpr i64 interval=24*SECOND;
struct Choice{string label,mode; int search=4,guard=4; bool fifo=false,reroute=true;};
static_assert(interval==SPAN && storage==CAPACITY && chunk==QUANTUM);
struct Store : Dual {
    using Dual::Dual;
    map<int,i64> until;
    deque<pair<i64,int>> queue;
    void installed(int k,i64 t){
        assert(has(k));
        until[k]=t+TTL;
        queue.emplace_back(t+TTL,k);
    }
    void expire(i64 t){
        while(!queue.empty()&&queue.front().first<=t){
            auto [u,k]=queue.front();queue.pop_front();
            if(until.count(k)&&until.at(k)==u){
                if(has(k))evict(k);
                until.erase(k);
            }
        }
    }
};
struct Enqueued{int k,remain; i64 at;};
struct Inbound{
    deque<Enqueued> pending;
    deque<pair<i64,int>> installing;
    i64 beginning=0,delayed=0,work=0,busy=0,bytes=0,issued=0,delivered=0,slow=0,blocked=0,max_residual=0,fg=0;
    // All writes issued at a refresh are eventually transmitted. FIFO reserves
    // the queue at once. Priority mode reserves at most one unfinished chunk.
    void send_until(i64 until,i64& nic,const Net& n,int d,int quantum){
        while(!pending.empty()){
            auto& x=pending.front();
            i64 start=max(nic,x.at);
            if(start>=until)break;
            int kb=min(quantum,x.remain);
            assert(kb>0&&start>=nic);
            if(quantum==chunk)beginning=start;
            nic=start+n.wire(kb);busy=nic;work+=n.wire(kb);
            x.remain-=kb;bytes+=kb;
            if(!x.remain){
                installing.emplace_back(nic+n.prop[d],x.k);
                pending.pop_front();
            }
        }
    }
    void complete(Store& c,i64 t){
        while(!installing.empty()&&installing.front().first<=t){
            i64 arrival=installing.front().first; c.expire(arrival);
            int k=installing.front().second;installing.pop_front();
            delivered+=c.bytes(k);
            auto b=c.total_written;
            c.put_slow(k);
            if(c.total_written>b)c.installed(k,arrival);
            slow+=c.total_written-b;
        }
    }
    void offer(Store& c,const Net& n,int d,i64 t,i64& nic,bool fifo){
        if(!pending.empty()||!installing.empty()){delayed++;return;}
        for(int k:c.refresh()){
            assert(!c.has(k));
            pending.push_back({k,c.bytes(k),t});issued+=c.bytes(k);
        }
        if(fifo&&!pending.empty()){beginning=max(nic,t);send_until(numeric_limits<i64>::max(),nic,n,d,INT32_MAX);}
    }
};
struct Done{
    i64 at;int seq;Job job;
    bool operator<(const Done&x)const{return tie(at,seq)>tie(x.at,x.seq);}
};
struct Engine{
    Online<10>& w;
    const Choice& arm;
    const Net& net;
    vector<Store> stores;
    array<Inbound,10> channel;
    priority_queue<Pending> waiting;
    priority_queue<Done> done;
    int serial=0;
    i64 next=interval,cutoff=26*interval,clock=0,overrides=0,feedback=0;
    i64 overhead=0;
    double fraction=0;
    array<Estimate,10> prior;
    array<int,10> credit{};
    int cap;
    Engine(Online<10>& ref,const Choice& a,int limit):w(ref),arm(a),net(ref.net),cap(limit){
        assert(net.shared&&net.nodes==10);
        stores.reserve(10);credit.fill(cap);
        for(int d=0;d<10;d++)stores.emplace_back(storage,arm.mode);
    }
    i64& lane(int d){return w.st.wire[d][d];}
    void move_to(i64 t){
        assert(t>=clock);clock=t;
        for(int d=0;d<10;d++){
            auto& pipe=channel[d];
            if(!arm.fifo)pipe.send_until(t,lane(d),net,d,chunk);
            pipe.complete(stores[d],t);
            stores[d].expire(t);
        }
    }
    void update(i64 t){
        if(arm.mode=="off")return;
        for(int d=0;d<10;d++){
            i64 issued=channel[d].issued;
            channel[d].offer(stores[d],net,d,t,lane(d),arm.fifo);
            credit[d]=cap-(channel[d].issued-issued);
            if(cap)assert(credit[d]>=0);
            fraction+=stores[d].short_share;
        }
    }
    void finish(const Job& j){
        // When a whole batch bypasses the directory it also avoids fills.
        if(omit.count(j.at))return;
        if(arm.mode=="off")return;
        for(int b=0;b<j.n;b++){
            Store& c=stores[j.dst];auto before=c.total_written;
            auto& x=j.b[b];auto& avail=credit[j.dst];
            c.finish(x.key,x.kb,!cap||x.kb<=avail);
            if(c.total_written>before)c.installed(x.key,clock);
            if(cap){
                avail-=int(c.total_written-before);assert(avail>=0);
            }
        }
    }
    // No lookup or CPU reservation uses the true mask, size or key.
    bool ask(const Job& j,const Block& b,i64 t){
        if(arm.mode=="off")return false;
        int d=j.dst;
        i64 end=max(t,w.st.cpu[d])+net.cpu(25,d);
        if(end>min(j.due,t+40000))return false;
        if(b.probe)return true;
        const auto &x=prior[d];
        double transfer=net.prop[d]+net.wire(200)+max(0LL,lane(d)-t);
        double own=net.cpu(b.mc,d);
        double value=(x.h-x.r)*own+x.r*max(0.,own-transfer);
        return value>net.cpu(25,d);
    }
    i64 last_seen=-1,step_hint=0; long long synced=0; std::set<i64> omit; long long bypass=0,preview_tests=0;
    void submit(const Jobs& jobs,i64 t,bool measured,size_t offset){
        bool check_batch=false;
        bool smart=arm.label.rfind("switch",0)==0;
        i64 local=0;
        for(const auto& x:jobs)local+=net.cpu(x.mc,x.dst);
        // At least one job per worker and a gap sufficient to do the
        // average job alone. No input category or scenario name is used.
        bool together=jobs.size()>=size_t(net.nodes) &&
                      (last_seen<0 || (t-last_seen)*i64(jobs.size())>=local);
        bool paced=arm.label=="pace";
        if(paced){
            // Compare one representative transfer with recomputation, and
            // bound the queued work that can justify holding a whole batch.
            i64 cost=0,remote=0,debt=0;
            for(const auto& x:jobs){
                cost+=net.cpu(400,x.dst);
                remote+=net.prop[x.dst]+net.wire(200);
            }
            for(int d=0;d<net.nodes;d++)
                debt=max(debt,max(w.st.cpu[d],lane(d))-t);
            together=(together||remote<=cost)&&debt*i64(jobs.size())<=local;
            smart=true;
        }
        if(smart)check_batch=together;
        bool sync=check_batch;
        if(sync)synced+=jobs.size();
        last_seen=t;
        bool bypass_now=false;
        std::vector<Pending> admissions;
        i64 barrier=t;
        auto timer=Clock::now();
        if(check_batch){
            // Blind dry-run: no cache masks, no future arrivals and no
            // mutations to the real controller. Account for preview runtime.
            Online<10> shadow=w;
            Jobs pilot=jobs;
            for(auto& j:pilot)for(int b=0;b<j.n;b++)j.b[b].cached=0;
            auto r=shadow.run(pilot,t,step_hint,true);
            preview_tests+=r.tries;
            bypass_now=(r.score.on==i64(jobs.size()));
            if(bypass_now){
                bypass+=jobs.size();
                if(smart)omit.insert(t);
            }
        }
        for(int j=0;j<int(jobs.size());j++){
            Pending e{t,serial++,offset+j,measured,jobs[j],0,0};
            int d=e.job.dst;
            for(int i=0;i<e.job.n;i++){
                auto& b=e.job.b[i];b.cached=0;
                if(bypass_now||!ask(e.job,b,t))continue;
                w.st.cpu[d]=max(w.st.cpu[d],t)+net.cpu(25,d);
                e.ready=w.st.cpu[d];e.queries++;e.feedback|=1u<<i;
            }
            assert(e.ready<=t+40000);
            barrier=max(barrier,e.ready);admissions.push_back(e);
        }
        for(auto& e:admissions){
            if(sync)e.ready=barrier;
            assert(e.ready<=t+40000);
            waiting.push(e);
        }
        overhead+=elapsed_ns(timer);
    }
    template<class Emit>void release(i64 t,i64 step,Emit emit){
        auto timer=Clock::now();
        Jobs q;vector<size_t> ids;
        const bool take=waiting.top().measured;
        i64 paid=0;
        while(!waiting.empty()&&waiting.top().ready==t&&waiting.top().measured==take){
            auto e=waiting.top();waiting.pop();
            auto& j=e.job;int d=j.dst;
            paid+=e.queries;
            for(unsigned mask=e.feedback;mask;mask&=mask-1){
                auto &b=j.b[__builtin_ctz(mask)];
                for(int u=0;u<net.nodes;u++)if(stores[u].has(b.key))b.cached|=1<<u;
                bool far=b.cached&&!(b.cached&(1<<d));
                if(b.probe){prior[d].update(b.cached!=0,far);feedback++;}
                if(far&&arm.reroute){
                    i64 arrival=max(lane(d),t)+net.wire(b.kb)+net.prop[d];
                    i64 local=max(w.st.cpu[d],t)+net.cpu(b.mc,d);
                    if(arrival>j.due || arrival>local){b.cached=0;overrides++;}
                }
                if(b.cached&(1<<d))stores[d].touch(b.key);
            }
            ids.push_back(e.index);q.push_back(j);
        }
        array<i64,10> before{};
        for(int v=0;v<10;v++){before[v]=lane(v);w.st.bg_end[v]=channel[v].busy;w.st.bg_start[v]=channel[v].beginning;}
        auto r=w.run(q,t,step,true);
        for(int v=0;v<10;v++){
            assert(lane(v)>=before[v]);
            if(lane(v)==before[v])continue;
            auto& pipe=channel[v];pipe.fg++;
            i64 residual=max(0LL,pipe.busy-t);
            if(!arm.fifo)assert(residual<=net.wire(chunk));
            pipe.blocked+=residual;pipe.max_residual=max(pipe.max_residual,residual);
        }
        auto& a=w.tick;
        assert(!a.queries&&r.score.look==0);
        a.queries=paid;r.score.look=paid*25;
        for(int j=0;j<int(q.size());j++)done.push({r.finish[j],serial++,q[j]});
        a.ns=overhead+elapsed_ns(timer);overhead=0;
        if(take)emit(q,r,a,ids);
    }
    template<class Emit>void advance(i64 t,i64 step,Emit emit){
        // A frame boundary sees only previously completed work. At a tie a
        // delivered transfer is visible before a lookup, never before delivery.
        for(;;){
            const i64 inf=numeric_limits<i64>::max();
            i64 u=min({next<cutoff?next:inf,done.empty()?inf:done.top().at,
                       waiting.empty()?inf:waiting.top().ready});
            if(u>t||u==inf)break;
            move_to(u);
            if(next==u&&u<cutoff){update(u);next+=interval;}
            while(!done.empty()&&done.top().at==u){finish(done.top().job);done.pop();}
            while(!waiting.empty()&&waiting.top().ready==u)release(u,step,emit);
        }
        move_to(t);
    }
};
}
