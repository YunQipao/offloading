// Event-driven replay of actual upstream artifact requests. Work is indivisible.
// No future duration, next reference or consumer identity enters the placement.
#include "pricing.hpp"
#include <queue>
#include <map>
#include <list>
#include <unordered_map>
#include <filesystem>
#include <functional>

namespace ci{
constexpr i64 interval=1800000; // UTC half hours in milliseconds
struct Task{string day;i64 at,due,elapsed;vector<int> parents,objects;};
using Jobs=vector<Task>;
struct Day{
    int n=0,on=0,local=0,remote=0,origin=0;
    i64 response=0,waiting=0,stage=0;
    vector<i64> times;
};
struct Recent{
    list<int> order;unordered_map<int,list<int>::iterator> pos;
    void erase(int k){
        if(pos.count(k)){order.erase(pos[k]);pos.erase(k);}
    }
    int insert(int k,int cap){
        assert(cap>0);
        bool add=!pos.count(k);
        erase(k);
        if(int(order.size())==cap)erase(order.back());
        order.push_front(k);pos[k]=order.begin();return add;
    }
};
struct Directory{
    string kind;int sites,slots,warm,fast;
    i64 next=0,slowwrites=0,fastwrites=0;
    Placement plan;
    array<int,10> cap;
    vector<int> demand,seen,cls,kb,active;
    vector<Recent> recent;
    array<double,5> den{};
    int peak=0;
    Directory(string k,int n,int keys,int storage,i64 start):
      kind(k),sites(n),slots(storage),warm(k=="hybrid"?3*storage/4:(k=="cap"||k=="density"?storage:0)),
      fast(k=="hybrid"?storage/4:k=="lru"?storage:0),next((start/interval+1)*interval),
      plan(n,keys),demand(keys),cls(keys),kb(keys,1),recent(n){cap.fill(warm);}
    void record(const Task&q){
        if(!warm)return;
        for(int k:q.objects){if(!demand[k]++)seen.push_back(k);den[0]++;}
    }
    void refresh(){
        if(!warm)return;
        auto old=plan.mask;
        if(kind=="density"){
            fill(plan.mask.begin(),plan.mask.end(),0);
            sort(seen.begin(),seen.end(),[&](int x,int y){return demand[x]!=demand[y]?demand[x]>demand[y]:x<y;});
            for(int j=0;j<min(warm,int(seen.size()));j++)plan.mask[seen[j]]=(1<<sites)-1;
        }else{
            plan.observe(demand,seen,cls,den);
            plan.update(kb,cap,[&](int k,int,bool replica){
                return plan.memory[k]*(.02/sites+(replica?0.:.06));
            },.01,.08,(next/interval)%sites);
        }
        for(int v=0;v<sites;v++){
            int used=0,add=0;
            for(int k=0;k<int(old.size());k++)if(plan.mask[k]&(1<<v)){
                used++;
                if(!(old[k]&(1<<v))){
                   if(!recent[v].pos.count(k))add++;
                   recent[v].erase(k);
                }
            }
            slowwrites+=add;
            if(kind!="density")assert(add<=int(.08*warm));
            assert(used<=warm&&used+int(recent[v].pos.size())<=slots);
        }
        for(int k:seen)demand[k]=0;
        seen.clear();den[0]=0;
    }
    void filled(int v,const Task&q){
        if(!fast)return;
        for(int k:q.objects)if(!(plan.mask[k]&(1<<v))){
            fastwrites+=recent[v].insert(k,fast);
        }
        assert(int(recent[v].pos.size())<=fast);
    }
    int visible(int k)const{
        int m=plan.mask[k];
        if(fast)for(int v=0;v<sites;v++)if(recent[v].pos.count(k))m|=1<<v;
        return m;
    }
};
struct Event{
    i64 tick;int type,id,node;
    bool operator<(const Event&b)const{return tie(tick,type,id)>tie(b.tick,b.type,b.id);}
};
void run(const Jobs&q,int keys,int servers,int space,string method,ostream&days,ostream&totals){
    const int n=q.size();
    vector<int> left(n);
    vector<vector<int>> depend(n);
    vector<i64> start(n),end(n);
    priority_queue<Event> ev;
    for(int j=0;j<n;j++){
        ev.push({q[j].at,2,j,0});
        left[j]=1+q[j].parents.size();
        for(int u:q[j].parents)depend.at(u).push_back(j);
    }
    set<pair<i64,int>> ready;
    vector<bool> busy(servers,false);
    Directory dir(method,servers,keys,space,ev.top().tick);
    map<string,Day> daily;
    ofstream marks("runs/Real/private/ci_"+to_string(servers)+"_"+to_string(space)+"_"+method+".u8",ios::binary);
    int done=0;
    while(!ev.empty()){
        i64 now=ev.top().tick;
        // No refresh after the last task has started.
        while(dir.next<=now&&done<n){
           dir.refresh();dir.next+=interval;
        }
        auto unlock=[&](int id){
           if(!--left[id]){ready.insert({q[id].due,id});dir.record(q[id]);}
        };
        while(!ev.empty()&&ev.top().tick==now){
            auto e=ev.top();ev.pop();
            if(e.type==0)dir.filled(e.node,q[e.id]);
            if(e.type==1){
                assert(busy[e.node]&&end[e.id]==now);busy[e.node]=false;
                for(int j:depend[e.id])unlock(j);
            }
            if(e.type==2)unlock(e.id);
        }
        while(!ready.empty()){
            int id=ready.begin()->second;
            const auto&x=q[id];
            int pick=-1,best=INT32_MAX,local=0,remote=0,cold=0;
            for(int v=0;v<servers;v++)if(!busy[v]){
                int a=0,b=0,c=0;
                for(int k:x.objects){
                    int m=dir.visible(k);
                    if(m&(1<<v))a++;else if(m)b++;else c++;
                }
                int time=method=="zero"?0:b*1000+c*4000+((method=="cold")?0:5*int(x.objects.size()));
                if(time<best){pick=v;best=time;local=a;remote=b;cold=c;}
            }
            if(pick<0)break;
            busy[pick]=true;ready.erase(ready.begin());
            // Service duration is used only after dispatch and never for ordering.
            assert(now>=x.at);for(int u:x.parents)assert(end[u]&&end[u]<=now);
            start[id]=now;end[id]=now+best+x.elapsed;
            if(dir.fast)ev.push({now+best,0,id,pick});
            ev.push({end[id],1,id,pick});
            auto&d=daily[x.day];d.n++;d.on+=end[id]<=x.due;
            d.local+=local;d.remote+=remote;d.origin+=cold;
            d.response+=end[id]-x.at;d.times.push_back(end[id]-x.at);
            d.waiting+=now-x.at;d.stage+=best;done++;
        }
    }
    assert(done==n&&ready.empty());
    for(int j=0;j<n;j++)marks.put(end[j]<=q[j].due?1:0);
    marks.close();assert(marks);
    Day sum;
    for(auto&it:daily){
        auto&d=it.second;
        sum.n+=d.n;sum.on+=d.on;sum.response+=d.response;sum.stage+=d.stage;sum.waiting+=d.waiting;
        sum.local+=d.local;sum.remote+=d.remote;sum.origin+=d.origin;
        sum.times.insert(sum.times.end(),d.times.begin(),d.times.end());
        days<<servers<<","<<space<<","<<method<<","<<it.first<<","<<d.n<<","<<d.on<<","<<d.local<<","<<d.remote<<","<<d.origin<<","<<d.stage<<","<<d.waiting<<","<<d.response<<"\n";
    }
    assert(sum.n==n);
    sort(sum.times.begin(),sum.times.end());
    totals<<servers<<","<<space<<","<<method<<","<<sum.n<<","<<sum.on<<","<<sum.local<<","<<sum.remote<<","<<sum.origin<<","<<dir.slowwrites<<","<<dir.fastwrites<<","<<sum.stage<<","<<sum.waiting<<","<<sum.response<<","<<sum.times[95*n/100]<<"\n";
}
}
int main(){
    namespace fs=std::filesystem;
    fs::create_directories("runs/Real/private");
    ifstream f("checks/ci_input.txt");
    int n,keys;f>>n>>keys;assert(f.good()&&n&&keys);
    ci::Jobs jobs(n);
    for(auto&j:jobs){
        int a,b;f>>j.day>>j.at>>j.due>>j.elapsed>>a;j.parents.resize(a);
        for(auto&x:j.parents)f>>x;
        f>>b;j.objects.resize(b);
        for(auto&x:j.objects)f>>x;
        assert(f&&j.elapsed>0&&b>0);
    }
    ofstream days("runs/Real/ci_days.csv"),totals("runs/Real/ci.csv");
    days<<"workers,slots,method,day,n,on_time,local,remote,origin,stage_ms,queue_ms,total_ms\n";
    totals<<"workers,slots,method,n,on_time,local,remote,origin,slow_writes,fast_writes,stage_ms,queue_ms,total_ms,p95_ms\n";
    for(int v:{4,10})for(int k:{64,256})for(string m:{"zero","cold","density","cap","lru","hybrid"})
        ci::run(jobs,keys,v,k,m,days,totals);
    days.close();totals.close();assert(days&&totals);
}
