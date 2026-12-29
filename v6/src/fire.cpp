// Replay anonymized Taskcluster metadata. Time, including the shared link, is in ms.
#include "adaptive.hpp"
#include <deque>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <queue>
#include <set>
#include <tuple>
#include <sys/stat.h>

#ifdef NDEBUG
#error "Keep verification assertions enabled"
#endif

namespace fire {
using namespace std;
using Ms = long long;
constexpr Ms frame=1800000, quantum=100;
struct Task {
    string day;
    Ms at, due, elapsed;
    vector<int> parents, objects;
};
using Jobs=vector<Task>;
struct Stats {
    Ms n=0,on=0,local=0,remote=0,origin=0,slow=0,fast=0;
    Ms stage=0,queue=0,total=0,fg=0,bg=0,fw=0,bw=0,query=0,cpu=0;
    Ms bg_count=0,expired=0,redundant=0,late_writes=0,blocked=0;
    vector<Ms> times;
    void report(ostream& s, const string& prefix) {
        assert(n>0 && n==Ms(times.size()) && on<=n);
        assert(stage==fg+fw+query && fg==1000*remote+4000*origin);
        assert(total==queue+stage+cpu && bg_count==slow+expired+redundant);
        sort(times.begin(),times.end());
        s<<prefix<<','<<n<<','<<on<<','<<local<<','<<remote<<','<<origin<<','<<slow
         <<','<<fast<<','<<stage<<','<<queue<<','<<total<<','<<times[(95*n-1)/100]
         <<','<<fg<<','<<bg<<','<<fw<<','<<bw<<','<<query<<','<<cpu<<','<<bg_count
         <<','<<expired<<','<<redundant<<','<<late_writes<<','<<blocked<<'\n';
    }
};
enum Kind { LINK, DONE, ARRIVE, LOOKUP, FRAME };
struct Event {
    Ms at;
    Kind kind;
    int id=0, site=0;
    bool operator<(const Event& b) const {
        return tie(at,kind,id,site)>tie(b.at,b.kind,b.id,b.site);
    }
};
struct Transfer {
    int site,id;   // task for foreground, object for background
    Ms at,work,left;
    Stats *day;
};
struct Sources {
    Ms local=0,remote=0,origin=0;
    Ms service() const { return 1000*remote+4000*origin; }
};

void run(const Jobs& q,int keys,int workers,int slots,string method,ostream& days,ostream& overall){
    const int n=int(q.size());
    const bool fifo=method.find("_fifo")!=string::npos;
    const string mode=method.substr(0,method.find('_'));
    vector<Dual> cache;
    cache.reserve(workers);
    for(int v=0;v<workers;v++)cache.emplace_back(slots,mode);
    map<string,Stats> daily;
    Stats total;
    vector<vector<Stats*>> last(workers,vector<Stats*>(keys,nullptr));
    vector<vector<Ms>> pending(workers,vector<Ms>(keys,0));
    vector<int> left(n);
    vector<vector<int>> depend(n);
    vector<Ms> dispatch(n),end(n),cost(n);
    vector<bool> occupied(workers,false);
    set<pair<Ms,int>> ready;
    priority_queue<Event> events;
    Ms cutoff=0;
    for(int i=0;i<n;i++){
        left[i]=1+int(q[i].parents.size());
        for(int u:q[i].parents)depend.at(u).push_back(i);
        events.push({q[i].at,ARRIVE,i});
        cutoff=max(cutoff,q[i].due);
    }
    Ms first=(events.top().at/frame+1)*frame;
    if(first<=cutoff)events.push({first,FRAME});

    deque<Transfer> fg,bg;
    Ms now=0,link_end=0,slice=0,demand=0,delivered=0;
    bool serving_bg=false;
    auto unlock=[&](int i){
        assert(left[i]>0);
        if(!--left[i])ready.emplace(q[i].due,i);
    };
    auto submit=[&](deque<Transfer>& line,int v,int id,Ms work,Stats *day){
        assert(work>0);
        line.push_back({v,id,now,work,work,day});demand+=work;
    };
    auto visible=[&](int k){
        int mask=0;
        for(int v=0;v<workers;v++)if(cache[v].has(k))mask|=1<<v;
        return mask;
    };
    auto refresh=[&](){
        // Apply all local evictions before choosing any refresh sources.
        vector<vector<int>> plans(workers);
        for(int v=0;v<workers;v++)plans[v]=cache[v].refresh();
        for(int v=0;v<workers;v++){
            auto& c=cache[v];
            for(int k:plans[v]){
                assert(!c.has(k)&&last[v][k]&&c.frames>0);
                // Renew a pending request without issuing its bytes twice.
                if(!pending[v][k])submit(bg,v,k,visible(k)?1000:4000,last[v][k]);
                pending[v][k]=c.frames;
            }
        }
    };
    // A completed input set enters history all at once, before computation.
    auto compute=[&](int v,int i){
        const auto& x=q[i];auto& c=cache[v];auto& day=daily[x.day];
        auto before=c.fast_writes;
        for(int k:x.objects){
            c.finish(k);
            last[v][k]=&day;
        }
        for(auto* s:{&total,&day}){
            s->stage+=now-dispatch[i];
            s->fast+=c.fast_writes-before;
            if(now>cutoff)s->late_writes+=c.fast_writes-before;
        }
        events.push({now+x.elapsed,DONE,i,v});
    };
    auto complete_slice=[&](){
        assert(slice>0&&now==link_end);
        auto& line=serving_bg?bg:fg;
        auto& x=line.front();
        assert(slice<=x.left);
        x.left-=slice;delivered+=slice;slice=0;
        if(x.left)return; // preemptible only between complete background slices
        Ms wait=now-x.at-x.work;assert(wait>=0);
        if(serving_bg){
            auto& c=cache[x.site];auto& epoch=pending[x.site][x.id];
            assert(epoch>0&&epoch<=c.frames);
            bool stale=epoch!=c.frames;
            auto before=c.slow_writes;
            if(!stale)c.put_slow(x.id);
            auto added=c.slow_writes-before;
            for(auto* s:{&total,x.day}){
                s->bg+=x.work;s->bw+=wait;s->bg_count++;s->slow+=added;
                s->expired+=stale;s->redundant+=!stale&&!added;
                if(now>cutoff)s->late_writes+=added;
            }
            epoch=0;
        }else{
            for(auto* s:{&total,x.day}){s->fg+=x.work;s->fw+=wait;}
            compute(x.site,x.id);
        }
        line.pop_front();
    };
    auto serve=[&](){
        if(slice|| (fg.empty()&&bg.empty()))return;
        assert(now>=link_end);
        serving_bg=fg.empty()||(fifo&&!bg.empty()&&bg.front().at<fg.front().at);
        auto& x=serving_bg?bg.front():fg.front();
        slice=serving_bg&&!fifo?min(quantum,x.left):x.left;
        assert(slice>0 && x.at<=now);
        link_end=now+slice;
        events.push({link_end,LINK});
    };
    // EDF selects a task. Only idle sites and committed replicas are visible.
    auto place=[&](int i)->bool {
        int v=-1;
        for(int u=0;u<workers;u++)if(!occupied[u]){v=u;break;}
        if(v<0)return false;
        const auto& x=q[i];auto& day=daily[x.day];
        vector<Sources> src(workers);
        for(int k:x.objects){
            int m=visible(k);
            for(int u=0;u<workers;u++)if(!occupied[u]){
                if(m&(1<<u))src[u].local++;
                else if(m)src[u].remote++;
                else src[u].origin++;
            }
        }
        for(int u=0;u<workers;u++)if(!occupied[u]&&src[u].service()<src[v].service())v=u;
        occupied[v]=true;
        assert(now>=x.at);
        for(int p:x.parents)assert(end[p]>0&&end[p]<=now);
        // Materialize a read snapshot. A later eviction cannot revoke this request.
        dispatch[i]=now;cost[i]=src[v].service();
        Ms query=mode=="off"?0:5*Ms(x.objects.size());
        for(auto* s:{&total,&day}){
            s->local+=src[v].local;s->remote+=src[v].remote;s->origin+=src[v].origin;
            s->queue+=now-x.at;s->query+=query;
        }
        events.push({now+query,LOOKUP,i,v});
        return true;
    };
    while(!events.empty()){
        now=events.top().at;
        // Drain simultaneous events before the next shared-link decision.
        do{
            while(!events.empty()&&events.top().at==now){
                auto e=events.top();events.pop();
                int i=e.id,v=e.site;
                switch(e.kind){
                case LINK: complete_slice();break;
                case ARRIVE: unlock(i);break;
                case DONE:{
                    assert(occupied[v]&&!end[i]);occupied[v]=false;end[i]=now;
                    auto& x=q[i];
                    for(auto* s:{&total,&daily[x.day]}){
                        s->n++;s->on+=now<=x.due;s->total+=now-x.at;s->cpu+=x.elapsed;
                        s->times.push_back(now-x.at);
                    }
                    for(int j:depend[i])unlock(j);
                    break;
                }
                case LOOKUP:{
                    if(!cost[i])compute(v,i);
                    else{
                        auto& day=daily[q[i].day];
                        if(slice&&serving_bg){
                            assert(link_end>now && (fifo||link_end-now<=quantum));
                            for(auto* s:{&total,&day})s->blocked+=link_end-now;
                        }
                        submit(fg,v,i,cost[i],&day);
                    }
                    break;
                }
                case FRAME:
                    refresh();
                    if(now+frame<=cutoff)events.push({now+frame,FRAME});
                    break;
                }
            }
            while(!ready.empty()&&place(ready.begin()->second))ready.erase(ready.begin());
        }while(!events.empty()&&events.top().at==now);
        serve();
    }
    assert(ready.empty()&&fg.empty()&&bg.empty()&&!slice&&total.n==n);
    assert(demand==delivered&&delivered==total.fg+total.bg&&total.blocked<=total.fw);
    Ms writes=0,refs=0;
    for(int v=0;v<workers;v++){
        const auto& c=cache[v];writes+=c.total_written;
        assert(!occupied[v]&&c.peak<=slots);
        for(auto p:pending[v])assert(!p);
    }
    for(const auto& x:q)refs+=x.objects.size();
    assert(writes==total.slow+total.fast&&refs==total.local+total.remote+total.origin);
    const string prefix=to_string(workers)+","+to_string(slots)+","+method;
    for(auto& d:daily)d.second.report(days,prefix+","+d.first);
    total.report(overall,prefix);
    ofstream bits("runs/private/fire_"+to_string(workers)+"_"+to_string(slots)+"_"+method+".u8",ios::binary);
    for(int i=0;i<n;i++)bits.put(char(end[i]<=q[i].due));
    bits.close();assert(bits);
}
}

int main(){
    using namespace std;
    umask(0077);
    ifstream in("checks/fire.txt");
    int n,keys;
    in>>n>>keys;assert(in&&n>0&&keys>1);
    fire::Jobs jobs(n);
    for(auto& t:jobs){
        int a,b;
        in>>t.day>>t.at>>t.due>>t.elapsed>>a;
        assert(in&&a>=0&&a<n&&t.at>0&&t.due>0&&t.elapsed>0);
        t.parents.resize(a);
        for(int& p:t.parents){in>>p;assert(in&&p>=0&&p<n);}
        in>>b;assert(in&&b>0&&b<keys);
        t.objects.resize(b);
        for(int& k:t.objects){in>>k;assert(in&&k>0&&k<keys);}
    }
    in>>ws;assert(in.eof());
    filesystem::create_directories("runs/private");
    filesystem::create_directories("results");
    ofstream days("results/fire_days.csv"),overall("results/fire.csv");
    string head="workers,slots,method";
    string columns=",n,on_time,local,remote,origin,slow_writes,fast_writes,stage_ms,queue_ms,total_ms,p95_ms,fg_ms,bg_ms,fg_wait_ms,bg_wait_ms,lookup_ms,cpu_ms,bg_count,bg_expired,bg_redundant,after_deadline_writes,bg_residual_ms\n";
    days<<head<<",day"<<columns;overall<<head<<columns;
    for(int workers:{4,10})for(int slots:{64,256})
        for(string mode:{"off","lru","fast","slow_fifo","slow","dual_fifo","dual","fixed","rank_fifo","rank"})
            fire::run(jobs,keys,workers,slots,mode,days,overall);
    days.close();overall.close();assert(days&&overall);
}
