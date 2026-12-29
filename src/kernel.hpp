#pragma once
#include "demand.hpp"
#include <cstring>
#include <map>
#include <deque>
#include <filesystem>
#include <sys/resource.h>
using Clock = chrono::steady_clock;
inline i64 elapsed_ns(Clock::time_point t){return chrono::duration_cast<chrono::nanoseconds>(Clock::now()-t).count();}
struct Policy {string label;bool cache,merge;int dup;bool joint,fixed=false;};
struct Block {int key,mc,kb;uint16_t cached=0; bool probe=false;};
struct Job {
    i64 at,due;int dst,app,n,mc;array<Block,10> b;
};
struct Lane {int v=-1;i64 start=0,end=0,finish=0;};
struct Costs {
    i64 on=0,base=0,extra=0,tx=0,lat=0,look=0,hits=0,joins=0,opens=0,readers=0,stored=0,remote=0,
        running=0,cross=0,exposed=0,linked=0,paid=0,crossread=0,lateWait=0;
    auto rank() const {return make_tuple(-on,extra,tx,lat);}
    void add(const Costs& x){
#define ACC(a) a+=x.a
        ACC(on);ACC(base);ACC(extra);ACC(tx);ACC(lat);ACC(look);ACC(hits);ACC(joins);ACC(opens);
        ACC(readers);ACC(stored);ACC(remote);ACC(running);ACC(cross);ACC(exposed);ACC(linked);
        ACC(paid);ACC(crossread);ACC(lateWait);
#undef ACC
    }
};
struct Result{
    Costs score;
    vector<i64> finish;
    int selected=0,tries=0;
    i64 ns=0;
    explicit Result(int n):finish(n,0){}
};
template<int M>struct Root{
    int node=-1,owner=-1;
    i64 start=0,end=0;
    array<i64,M> arrival{};
};
template<int M>struct Live{
    int key=-1;
    bool saved=false;
    Root<M> root,copy;
};
struct Net{
    int nodes=0,mbps=1000;
    array<int,35> mhz{},prop{};
    bool B=false;
    i64 cpu(int mc,int v)const{return divideup(i64(mc)*1000000,mhz[v]);}
    i64 wire(int kb)const{return divideup(i64(kb)*8000,mbps);}
};
struct Recorder{
    ofstream events;
    bool enabled=false;
    explicit Recorder(const string &path):events(path){
        events<<"case,method,epoch,request,block,kind,src,dst,start,end,ready,deadline,arrival,key,mc,kb\n";
    }
    string name,policy;
    i64 point=0;
    const Job* q=nullptr;
    int id=0,b=0;
    void log(const char* k,int v,int d,i64 a,i64 z,i64 ready,int mc,int kb){
        if(enabled)events<<name<<","<<policy<<","<<point<<","<<id<<","<<b<<","<<k<<","<<v<<","<<d<<","<<a<<","<<z<<","<<ready<<","<<q->due<<","<<q->at<<","<<q->b[b].key<<","<<mc<<","<<kb<<"\n";
    }
};
template<int M>struct State{
    array<i64,M> cpu{};
    array<array<i64,M>,M> wire{};
    array<int,M> space{};
    array<int,(M==10?1:500)> index{};
    vector<Live<M>> live;
    i64 budget=0,used=0,window=-1;
    State(){index.fill(-1);}
    void reset(i64 t){
        if constexpr(M==10){
            size_t n=0;
            for(size_t i=0;i<live.size();++i) if(live[i].root.end>t){
                if(n<i)live[n]=live[i];
                n++;
            }
            live.resize(n);
        }else if(t/(6*SECOND)!=window){
            live.clear();index.fill(-1);space.fill(0);window=t/(6*SECOND);
        }
    }
    Live<M>* get(int k,bool create){
        if(k<0)return nullptr;
        if constexpr(M==10){
            for(auto &x:live)if(x.key==k)return &x;
        }else{
            assert(k<500);
            if(index[k]!=-1)return &live[index[k]];
            if(create)index[k]=int(live.size());
        }
        if(!create)return nullptr;
        live.emplace_back();live.back().key=k;return &live.back();
    }
};
template<int M>struct Scheduler{
    State<M> st,trial,keep;
    struct Miss {int j,k,mc,kb,d,avoid; i64 due; array<i64,M> ready;};
    vector<Miss> missing;
    vector<pair<int,bool>> links;
    map<int,int> site;
    bool proposing=false,capture=false;
    int job_id=0;
    const Net& net;
    Policy p;
    Recorder *audit;
    Scheduler(const Net &n,const Policy& mode,Recorder *au):net(n),p(mode),audit(au){}
    i64 arrive(const State<M>&s,int v,int d,i64 t,int kb)const{
        if(v==d)return t;
        return max(t,s.wire[v][d])+net.wire(kb)+net.prop[d];
    }
    i64 send(State<M>&s,int v,int d,i64 t,int kb,Costs& c,Recorder* a){
        if(v==d)return t;
        i64 start=max(t,s.wire[v][d]),b=start+net.wire(kb);
        s.wire[v][d]=b;c.tx+=kb;c.remote++;
        if(a)a->log("link",v,d,start,b,b+net.prop[d],0,kb);
        return b+net.prop[d];
    }
    Lane locate(const State<M>&s,const Block &b,int d,i64 now,i64 due,int avoid,bool local){
        Lane best;best.finish=numeric_limits<i64>::max();
        for(int v=0;v<net.nodes;v++){
            if(v==avoid)continue;
            i64 t=max(now,s.cpu[v]),end=t+net.cpu(b.mc,v),f=arrive(s,v,d,end,b.kb);
            if(local&&v==d&&f<=due)return {v,t,end,f};
            if(f<best.finish||(f==best.finish&&v==d))best={v,t,end,f};
        }
        return best;
    }
    void start(State<M>&s,Root<M>&r,const Lane&lane,const Block&b,int app,bool copy,Costs&c,Recorder* a){
        assert(lane.v>=0&&lane.start>=s.cpu[lane.v]&&lane.end>lane.start);
        s.cpu[lane.v]=lane.end;
        r.node=lane.v;r.start=lane.start;r.end=lane.end;r.owner=app;r.arrival.fill(0);
        if(copy){
            c.opens++;c.extra+=b.mc;s.used+=b.mc;
            assert(5*s.used<=s.budget);
        } else c.base+=b.mc;
        if(a)a->log(copy?"copy":"base",r.node,r.node,r.start,r.end,r.end,b.mc,b.kb);
    }
    i64 predict(const State<M>&s,const Root<M>&r,int d,i64 t,int kb)const{
        if(r.arrival[d])return max(r.arrival[d],t);
        return arrive(s,r.node,d,max(r.end,t),kb);
    }
    i64 deliver(State<M>&s,Root<M>&r,int d,i64 t,int kb,Costs&c,Recorder* a){
        if(r.arrival[d]==0)r.arrival[d]=send(s,r.node,d,max(t,r.end),kb,c,a);
        return max(r.arrival[d],t);
    }
    i64 block(State<M>&s,const Job&q,const Block& b,i64 now,bool local,int dup,Costs&c,Recorder *a){
        const int d=q.dst; i64 t=now;
        if constexpr(M==10){
            if(p.cache){
                // Search was charged before the common schedule. Only paid masks are visible.
                uint16_t mask=b.cached;
                if(mask){
                    c.hits++;c.exposed+=b.mc;
                    if(mask&(1u<<d))return t;
                    int v=-1;i64 f=numeric_limits<i64>::max();
                    for(unsigned x=mask;x;x&=x-1){
                        int y=__builtin_ctz(x);
                        i64 cand=arrive(s,y,d,t,b.kb);
                        if(cand<f){f=cand;v=y;}
                    }
                    assert(v>=0);return send(s,v,d,t,b.kb,c,a);
                }
            }
        }
        Live<M>* r=nullptr;
        if(b.key>=0&&(p.merge||(!net.B&&p.cache)))r=s.get(b.key,false);
        bool pending=r&&r->root.end>now;
        if(r&&((pending&&p.merge)||(!pending&&r->saved&&p.cache))){
            auto &primary=r->root;
            const i64 wait=predict(s,primary,d,t,b.kb);
            if(pending&&primary.start<=now){c.running++;if(primary.owner!=q.app)c.cross++;}
            if(pending&&wait>q.due)c.lateWait++;
            if(proposing&&pending&&wait>q.due&&r->copy.node<0&&5*(s.used+b.mc)<=s.budget){
                int v=site.count(b.key)?site.at(b.key):-1;
                if(v>=0&&v!=primary.node){
                    i64 t0=max(t,s.cpu[v]),t1=t0+net.cpu(b.mc,v);
                    Lane x={v,t0,t1,arrive(s,v,d,t1,b.kb)};
                    start(s,r->copy,x,b,q.app,true,c,a);
                    return deliver(s,x.finish<wait?r->copy:primary,d,t,b.kb,c,a);
                }else if(capture&&v<0){
                    Miss item{job_id,b.key,b.mc,b.kb,d,primary.node,q.due,{}};
                    for(int w=0;w<net.nodes;w++)item.ready[w]=max(t,s.cpu[w])+net.cpu(b.mc,w);
                    missing.push_back(item);
                }
            }
            if((dup==2||proposing)&&r->copy.node>=0){
                i64 other=predict(s,r->copy,d,t,b.kb);
                if(other<wait){
                    c.readers++;c.exposed+=b.mc;
                    links.emplace_back(job_id,q.app!=r->copy.owner);
                    if(q.app!=r->copy.owner)c.crossread++;
                    return deliver(s,r->copy,d,t,b.kb,c,a);
                }
            }
            if(!proposing&&dup&&pending&&r->copy.node<0&&wait>q.due&&5*(s.used+b.mc)<=s.budget){
                Lane x=locate(s,b,d,t,q.due,primary.node,local);
                if(x.finish<=q.due){
                    start(s,r->copy,x,b,q.app,true,c,a);
                    return deliver(s,r->copy,d,t,b.kb,c,a);
                }
            }
            c.exposed+=b.mc;
            if(pending)c.joins++;else c.hits++;
            return deliver(s,primary,d,t,b.kb,c,a);
        }
        Lane x=locate(s,b,d,t,q.due,-1,local);
        if(!r&&b.key>=0&&(p.merge||(!net.B&&p.cache)))r=s.get(b.key,true);
        // Cache-only never shares unfinished work. Retain the first reservation.
        if(r&&(!pending||p.merge)){
            if(!r->saved){
                r->copy.node=-1;
                auto &z=r->root;
                start(s,z,x,b,q.app,false,c,a);
                if(!net.B&&p.cache&&s.space[x.v]+b.kb<=100000){
                    r->saved=true;s.space[x.v]+=b.kb;c.stored+=b.kb;
                    assert(s.space[x.v]<=100000);
                }
                return deliver(s,z,d,t,b.kb,c,a);
            }
        }
        Root<M> tmp;
        start(s,tmp,x,b,q.app,false,c,a);
        return deliver(s,tmp,d,t,b.kb,c,a);
    }
    void schedule(State<M>&s,const vector<Job>&jobs,const vector<int>&order,int mode,int dup,i64 now,Result&r,Recorder *a){
        missing.clear();links.clear();r.score=Costs{};
        for(auto j:order){
            job_id=j;const Job &q=jobs[j];
            assert(q.at<=now);
            i64 end=now;
            if(a){a->q=&q;a->id=j;}
            assert(q.n>=1&&q.n<=10);int ids[16];iota(ids,ids+q.n,0);
            if(q.n>1&&mode!=0)sort(ids,ids+q.n,[&](int x,int y){return q.b[x].mc>q.b[y].mc;});
            for(int z=0;z<q.n;z++){
                int k=ids[z];
                if(a)a->b=k;
                i64 f=block(s,q,q.b[k],now,mode==4,end>q.due?0:dup,r.score,a);
                end=max(end,f);
                if(a)a->log("read",q.dst,q.dst,now,f,f,0,q.b[k].kb);
            }
            if(a)a->log("finish",q.dst,q.dst,now,end,end,0,0);
            r.finish[j]=end;r.score.on+=end<=q.due;r.score.lat+=end-q.at;
        }
    }
};
