#pragma once
#include "replay.hpp"
#include "adaptive.hpp"
#include <queue>
namespace six {
constexpr int storage=3600,chunk=32;
constexpr i64 interval=24*SECOND;
struct Choice{string label,mode; int search=4,guard=4; bool fifo=false,reroute=true;};
const vector<Choice> designs={
  {"off","off"},{"slow_fifo","slow",4,4,true},{"slow","slow"},
  {"rank_fifo","rank",4,4,true},{"rank","rank"},{"lru","lru"},{"fast","fast"},
  {"fixed","fixed"},{"dual_fifo","dual",4,4,true},{"dual","dual",4,4,false,false},
  {"open","dual",4,0},{"cpu","dual",2,3},{"joint","dual"},{"first","dual",3,4},{"merge","dual",0,0},{"budget","dual"}
};
vector<Config> configs(){
    vector<Config> result;
    for(auto &x:designs)result.push_back({x.label,x.mode=="off"?0:2,x.search,x.guard>0,true,true,x.guard});
    return result;
}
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
    void complete(Dual& c,i64 t){
        while(!installing.empty()&&installing.front().first<=t){
            int k=installing.front().second;installing.pop_front();
            delivered+=c.bytes(k);
            auto b=c.total_written;
            c.put_slow(k);
            slow+=c.total_written-b;
        }
    }
    void offer(Dual& c,const Net& n,int d,i64 t,i64& nic,bool fifo){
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
    vector<Dual> stores;
    array<Inbound,10> channel;
    priority_queue<Pending> waiting;
    priority_queue<Done> done;
    int serial=0;
    i64 next=interval,cutoff=26*interval,clock=0,overrides=0,feedback=0;
    i64 overhead=0;
    double fraction=0;
    array<Estimate,10> prior;
    array<int,10> credit{};
    Engine(Online<10>& ref,const Choice& a):w(ref),arm(a),net(ref.net){
        assert(net.shared&&net.nodes==10);
        stores.reserve(10);credit.fill(storage*8/100);
        for(int d=0;d<10;d++)stores.emplace_back(storage,arm.mode);
    }
    i64& lane(int d){return w.st.wire[d][d];}
    void move_to(i64 t){
        assert(t>=clock);clock=t;
        for(int d=0;d<10;d++){
            auto& pipe=channel[d];
            if(!arm.fifo)pipe.send_until(t,lane(d),net,d,chunk);
            pipe.complete(stores[d],t);
        }
    }
    void update(i64 t){
        if(arm.mode=="off")return;
        for(int d=0;d<10;d++){
            i64 issued=channel[d].issued;
            channel[d].offer(stores[d],net,d,t,lane(d),arm.fifo);
            credit[d]=storage*8/100-(channel[d].issued-issued);
            if(arm.label=="budget")assert(credit[d]>=0);
            fraction+=stores[d].short_share;
        }
    }
    void finish(const Job& j){
        if(arm.mode=="off")return;
        for(int b=0;b<j.n;b++){
            Dual& c=stores[j.dst];auto before=c.total_written;
            auto& x=j.b[b];auto& avail=credit[j.dst];
            c.finish(x.key,x.kb,arm.label!="budget"||x.kb<=avail);
            if(arm.label=="budget"){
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
    void submit(const Jobs& jobs,i64 t,bool measured,size_t offset){
        auto timer=Clock::now();
        for(int j=0;j<int(jobs.size());j++){
            Pending e{t,serial++,offset+j,measured,jobs[j],0,0};
            int d=e.job.dst;
            for(int i=0;i<e.job.n;i++){
                auto& b=e.job.b[i];b.cached=0;
                if(!ask(e.job,b,t))continue;
                w.st.cpu[d]=max(w.st.cpu[d],t)+net.cpu(25,d);
                e.ready=w.st.cpu[d];e.queries++;e.feedback|=1u<<i;
            }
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
struct Panel:Replay{
    vector<Engine> engines;
    i64 step;
    Panel(int seed,string path,string env,const Net&net,i64 g):Replay(seed,path,env,net,configs()),step(g){
        engines.reserve(designs.size());
        for(size_t i=0;i<designs.size();i++)engines.emplace_back(online[i],designs[i]);
    }
    void feed6(const Jobs& jobs,i64 t,bool measure){
        size_t offset=flags.size();
        if(measure)flags.resize(offset+jobs.size());
        mix(hash,t);mix(hash,measure);
        for(const auto& j:jobs){
            mix(hash,j.at);mix(hash,j.due);mix(hash,j.dst);mix(hash,j.app);mix(hash,j.n);
            for(int i=0;i<j.n;i++){
                auto &b=j.b[i];mix(hash,b.key+2);mix(hash,b.mc);mix(hash,b.kb);mix(hash,b.probe);
            }
        }
        for(size_t a=0;a<engines.size();a++){
            auto& e=engines[a];
            e.advance(t,step,emitter(a));e.submit(jobs,t,measure,offset);
            e.advance(t,step,emitter(a));
        }
    }
    void end6(){
        std::filesystem::create_directories(root);
        ofstream out(root+"/net_"+env+"_"+to_string(seed)+".csv");
        out<<"seed,env,method,hash,mbps,slow_kb,fast_kb,bg_kb,delivered_kb,fg_events,residual_us,peak_us,rerouted,probes,short_share,peak_kb,fast_writes,slow_writes,deferred,direct_wait_us,peak_wait_us,all_tx_kb,fg_us,bg_us,max_end_us\n";
        for(size_t a=0;a<engines.size();a++){
            auto& e=engines[a];e.advance(numeric_limits<i64>::max(),step,emitter(a));
            i64 deferred=0,fg_us=0,bg_us=0,last=0,slow=0,total=0,tx=0,got=0,events=0,blocked=0,worst=0,peak=0,fw=0,sw=0;
            for(int d=0;d<10;d++){
                auto &p=e.channel[d];auto& c=e.stores[d];
                assert(p.bytes==p.issued&&p.delivered==p.bytes&&p.slow<=p.bytes);
                assert(p.pending.empty()&&p.installing.empty()&&c.peak<=storage);
                deferred+=p.delayed;
                fg_us+=e.w.st.busy_us[d];bg_us+=p.work;last=max(last,e.lane(d));
                assert(e.lane(d)>=p.work+e.w.st.busy_us[d]);
                slow+=p.slow;total+=c.total_written;tx+=p.bytes;got+=p.delivered;
                events+=p.fg;blocked+=p.blocked;worst=max(worst,p.max_residual);
                peak=max(peak,c.peak);fw+=c.fast_writes;sw+=c.slow_writes;
            }
            const int bound=e.arm.fifo?(e.arm.mode=="rank"?storage:storage*8/100):chunk;
            assert(e.w.st.peak_block<=network.wire(bound));
            assert(e.w.st.direct_hold<=bg_us);
            assert(e.w.st.all_tx>=logs[a].c.tx);
            if(e.arm.label=="budget")assert(total-slow+tx<=26*10*(storage*8/100));
            writes(a,total,double(slow)/storage);
            out<<seed<<","<<env<<","<<designs[a].label<<","<<hash<<","<<network.mbps<<","<<slow<<","<<total-slow<<","<<tx<<","<<got<<","<<events<<","<<blocked<<","<<worst<<","<<e.overrides<<","<<e.feedback<<","<<e.fraction/250.<<","<<peak<<","<<fw<<","<<sw<<","<<deferred<<","<<e.w.st.direct_hold<<","<<e.w.st.peak_block<<","<<e.w.st.all_tx<<","<<fg_us<<","<<bg_us<<","<<last<<"\n";
        }
        out.close();assert(out);Replay::finish();
    }
};
}
