// Replay historical, non-aborted Redset arrivals. Deadline and speed are not inferred.
#include "pricing.hpp"
#include <sstream>
#include <list>
#include <unordered_map>
#ifdef NDEBUG
#error "Build with assertions"
#endif

namespace {
constexpr i64 PERIOD_NS = 1800LL * 1000000000;
struct Request { i64 arrival, completion; int key, cached, valid, ready; };
struct Event {
    i64 t;
    int complete, id;
    bool operator<(const Event &b) const {
        // At a tie, all arrivals see only earlier completions.
        return tie(t,complete,id) < tie(b.t,b.complete,b.id);
    }
};

struct Trace {
    int instance;
    i64 valid=0, ready=0, cached=0;
    vector<Request> q;
    vector<Event> timeline;
    explicit Trace(int id): instance(id) {
        ifstream in("checks/sql_"+to_string(id)+".csv");
        string line;
        assert(in && getline(in,line));
        assert(line=="at_ns,finish_ns,key,cached,valid,ready");
        while(getline(in,line)){
            replace(line.begin(),line.end(),',',' ');
            istringstream row(line);
            Request x{};
            row>>x.arrival>>x.completion>>x.key>>x.cached>>x.valid>>x.ready;
            assert(row && x.arrival>0 && x.arrival<=x.completion);
            int pos=q.size();
            assert(!pos||x.arrival>=q.back().arrival);
            assert(0<=x.key&&x.key<=pos);
            assert(0<=x.ready&&x.ready<=x.valid&&x.valid<=x.cached&&x.cached<=1);
            if(x.valid){
                assert(x.key<pos);
                const auto &source=q[x.key];
                assert(!source.cached&&source.arrival<x.arrival);
                assert((source.completion<x.arrival)==bool(x.ready));
                assert(source.completion<=x.completion);
            } else assert(x.key==pos);
            q.push_back(x);
            timeline.push_back({x.arrival,0,pos});
            timeline.push_back({x.completion,1,pos});
            cached+=x.cached;valid+=x.valid;ready+=x.ready;
        }
        assert(in.eof()&&!q.empty());
        sort(timeline.begin(),timeline.end());
    }
};

struct Stats {
    string label;
    i64 covered=0,writes=0,frame_writes=0,max_frame=0,fill=0;
    void write(i64 amount=1){ writes+=amount; frame_writes+=amount; }
    void boundary(){
        max_frame=max(max_frame,frame_writes);frame_writes=0;
    }
    void score(const Request&x,bool hit){
        // Read the reference labels only to audit the hit, never to place keys.
        assert(!hit||x.ready);
        covered+=hit;
    }
    void output(ostream &out,const Trace &a,int cap,i64 frames){
        boundary();
        assert(covered<=a.ready&&fill<=cap);
        out<<a.instance<<','<<cap<<','<<label<<','<<a.q.size()<<','<<a.cached<<','
           <<a.valid<<','<<a.ready<<','<<covered<<','<<writes<<','<<frames<<','
           <<fill<<','<<max_frame<<'\n';
    }
};

struct LRU {
    int capacity;
    bool second;
    Stats stats;
    vector<unsigned char> hit;
    list<int> recent;
    unordered_map<int,list<int>::iterator> index;
    LRU(int cap, bool twice, int n): capacity(cap),second(twice),
        stats{twice?"lru2":"lru"},hit(n) {}
    void arrive(int i,const Request& x){
        auto found=index.find(x.key);
        hit[i]=found!=index.end();
        stats.score(x,hit[i]);
        if(hit[i]) recent.splice(recent.begin(),recent,found->second);
    }
    void complete(int i,int key,int repeats){
        if(hit[i]||(second&&repeats<2))return;
        auto found=index.find(key);
        if(found!=index.end()){
            recent.splice(recent.begin(),recent,found->second);
            return;
        }
        if(int(index.size())==capacity){
            index.erase(recent.back());recent.pop_back();
        }
        recent.push_front(key);
        index.emplace(key,recent.begin());
        stats.write();
        stats.fill=max<i64>(stats.fill,index.size());
        assert(int(index.size())<=capacity&&recent.size()==index.size());
    }
};

void run(ostream& out,const Trace &trace,int cap){
    int n=trace.q.size();
    LRU lru(cap,false,n),lru2(cap,true,n);
    Stats density{"density"},priced{"cap"};
    vector<int> total(n),freq(n),seen,unit(n,1),cls(n,0),last;
    vector<unsigned char> resident(n);
    Placement placement(1,n);
    array<int,10> capacity{};capacity[0]=cap;
    array<double,5> den{};
    auto frame=[&](){
        for(auto *p:{&density,&priced,&lru.stats,&lru2.stats})p->boundary();
        // Density policy ranks the previous half-hour's completed keys only.
        sort(seen.begin(),seen.end(),[&](int a,int b){
            return freq[a]!=freq[b]?freq[a]>freq[b]:a<b;
        });
        int retained=min<int>(cap,seen.size());
        for(int i=0;i<retained;i++)if(!resident[seen[i]])density.write();
        for(int k:last)resident[k]=0;
        last.assign(seen.begin(),seen.begin()+retained);
        for(int k:last)resident[k]=1;
        density.fill=max<i64>(density.fill,retained);
        // One application, object size one. No special first-frame allocation.
        placement.observe(freq,seen,cls,den);
        auto benefit=[&](int k,int v,bool replica){
            assert(v==0&&!replica);
            return .08*placement.memory[k];
        };
        int previous=0;
        for(int k:placement.history)previous+=placement.mask[k];
        auto changed=placement.update(unit,capacity,benefit,.01,.08,0);
        if(changed){
            int occupied=0,added=0;
            for(int k:placement.active)added-=placement.mask[k];
            placement.active.clear();
            for(int k:placement.history)if(placement.mask[k]){
                placement.active.push_back(k);occupied++;
            }
            added+=occupied;
            assert(0<=added&&added<=int(.08*cap)&&occupied<=cap);
            priced.write(added);
        } else assert(previous==int(placement.active.size()));
        priced.fill=max<i64>(priced.fill,placement.active.size());
        for(int k:seen)freq[k]=0;
        seen.clear();den[0]=0;
    };
    const auto start=trace.timeline.front().t/PERIOD_NS;
    i64 period=start;
    for(const auto& e:trace.timeline){
        while(period<e.t/PERIOD_NS){ frame(); period++; }
        const auto&x=trace.q[e.id];
        if(!e.complete){
            lru.arrive(e.id,x);lru2.arrive(e.id,x);
            density.score(x,resident[x.key]);
            priced.score(x,placement.mask[x.key]);
        } else {
            int k=x.key;
            if(!freq[k]++)seen.push_back(k);
            den[0]++;
            ++total[k];
            lru.complete(e.id,k,total[k]);lru2.complete(e.id,k,total[k]);
        }
    }
    assert(accumulate(total.begin(),total.end(),0LL)==n);
    for(auto *p:{&lru.stats,&lru2.stats,&density,&priced})
        p->output(out,trace,cap,period-start+1);
    assert(priced.max_frame<=i64(.08*cap));
}
}
int main(){
    ofstream out("runs/Real/sql.csv");assert(out);
    out<<"instance_id,capacity,method,requests,cached,valid,ready,covered,writes,frames,max_fill,max_frame_writes\n";
    for(int id:{10,37,66,73,101,104,105,113,135,139,157}){
        Trace trace(id);
        for(int capacity:{256,1024})run(out,trace,capacity);
        cout<<"instance "<<id<<" valid "<<trace.valid<<" ready "<<trace.ready<<endl;
    }
    out.close();assert(out);
    return 0;
}
