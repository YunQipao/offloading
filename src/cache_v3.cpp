// Experiment 3. CPU-only synthetic streaming replay. Build with assertions enabled.
#include "demand.hpp"
#include <filesystem>
#include <queue>
#ifdef NDEBUG
#error "Keep assertions enabled"
#endif
namespace fs=std::filesystem;
namespace {
using Clock=chrono::steady_clock;
enum Mode {MERGE,ALWAYS,HISTORY,ADAPT,FREE,LAG};
const string names[]={"merge","always","history","adaptive","free","adaptive_lag"};
const pair<int,int> comps[]={{ADAPT,ALWAYS},{ADAPT,HISTORY},{ADAPT,MERGE},{HISTORY,ALWAYS},{HISTORY,MERGE},{ALWAYS,MERGE},{FREE,ALWAYS},{LAG,ADAPT}};
constexpr int PROBE_INTERVAL=40;
struct Header {i64 tick,due;int dst,app;}; // opaque request metadata available BEFORE lookup
struct InputEx {Header h; i64 at;int key,kb;uint16_t mask,keep;bool probe;};
struct Stats {
    i64 n=0,on=0,queries=0,hits=0,local=0,probes=0,merged=0,base=0,search=0,tx=0,writes=0;
    i64 us=0,queue=0,searchqueue=0,gate=0,nsamples=0,margin=0;
    void add(const Stats& s){
#define AC(x) x+=s.x
        AC(n);AC(on);AC(queries);AC(hits);AC(local);AC(probes);AC(merged);AC(base);AC(search);AC(tx);
        AC(writes);AC(us);AC(queue);AC(searchqueue);AC(gate);AC(nsamples);AC(margin);
#undef AC
    }
};
struct Live {i64 end=0;int v=-1;array<i64,10> at{};};
struct Feedback {
    i64 when;int app;bool hit,remote;
    bool operator<(const Feedback& x) const {return when>x.when;}
};
struct History {
    double p=.5,other=.05;
    void observe(bool hit,bool remote){
        p+=(double(hit)-p)/128.;
        other+=(double(remote)-other)/128.;
        assert(p>=0 && p<=1 && other<=p+1e-12);
    }
};
struct Policy {
    const BEnv &env;
    const int mode;
    array<i64,10> cpu{},published{};
    i64 wire[10][10]{};
    i64 work[5][10]{},lookup[10]{};
    vector<Live> live;
    Stats s,total;
    vector<int> hist;
    History h[5];
    priority_queue<Feedback> feedback;
    Policy(const BEnv&e,int i):env(e),mode(i),live(e.total),hist(30001){
        for(int v=0;v<10;v++){
            lookup[v]=divideup(25*SECOND,e.mhz[v]);
            for(int a=0;a<5;a++)work[a][v]=divideup(e.work[a]*SECOND,e.mhz[v]);
        }
    }
    inline i64 arrive(int v,int d,i64 time,int kb) const {
        return v==d?time:max(time,wire[v][d])+kb*8LL+env.prop[d];
    }
    inline i64 send(int v,int d,i64 time,int kb){
        if(v==d)return time;
        wire[v][d]=max(time,wire[v][d])+kb*8LL;s.tx+=kb;
        return wire[v][d]+env.prop[d];
    }
    inline i64 earliest(int a,int d,i64 t,int kb,int &v) const{
        i64 best=numeric_limits<i64>::max();
        for(int x=0;x<10;x++){
            i64 f=arrive(x,d,max(t,cpu[x])+work[a][x],kb);
            if(f<best||(f==best&&x==d)){best=f;v=x;}
        }
        return best;
    }
    // Neither key, size, cache status nor scenario probability is available to this function.
    bool decide(Header q,bool probe){
        while(!feedback.empty()&&feedback.top().when<=q.tick){
            auto x=feedback.top();feedback.pop();
            h[x.app].observe(x.hit,x.remote);
        }
        if(probe)return true;
        int d=q.dst,a=q.app;
        double p=h[a].p;
        if(mode==HISTORY)return p>=.30;
        i64 now=q.tick+(mode==LAG?10:0);
        i64 t=max(now,cpu[d])+lookup[d];
        if(t>q.due||p*env.work[a]<=25.)return false;
        int ignored=-1;
        i64 skip=earliest(a,d,now,200,ignored);
        if(skip>q.due)return true;
        i64 miss=earliest(a,d,t,200,ignored);
        if(miss>q.due)return false;
        double expected=(1.-p)*(miss-t)+h[a].other*(env.prop[d]+1600.);
        return expected < double(skip-t);
    }
    i64 job(const InputEx& x){
        const auto &q=x.h;
        int a=q.app,d=q.dst;
        const i64 now=q.tick+(mode==LAG?10:0);
        i64 t=now;
        bool search=mode!=MERGE;
        if(mode==ADAPT||mode==HISTORY||mode==LAG){
            if((s.n&1023)==0){
                auto st=Clock::now();
                search=decide(q,x.probe);
                s.gate+=chrono::duration_cast<chrono::nanoseconds>(Clock::now()-st).count();
                s.nsamples++;
            }else search=decide(q,x.probe);
            if(x.probe)s.probes++;
        }
        if(search){
            s.queries++;
            if(mode!=FREE){
                i64 start=max(t,cpu[d]);s.searchqueue+=start-t;s.queue+=start-t;
                t=start+lookup[d];cpu[d]=t;s.search+=25;
            }
            uint16_t mask=x.mask;
            for(unsigned b=mask&~x.keep;b;b&=b-1){
                int v=__builtin_ctz(b);
                if(q.tick<published[v])mask&=~(1u<<v);
            }
            bool local=(mask&(1u<<d))!=0;
            if(x.probe&&(mode==ADAPT||mode==HISTORY||mode==LAG)){
                feedback.push({t,a,mask!=0,mask!=0&&!local});
            }
            if(mask){
                s.hits++;
                if(local){s.local++;return t;}
                int v=-1;
                i64 best=numeric_limits<i64>::max();
                for(unsigned z=mask;z;z&=z-1){
                    int y=__builtin_ctz(z);
                    i64 f=arrive(y,d,t,x.kb);
                    if(f<best){best=f;v=y;}
                }
                assert(v>=0);
                return send(v,d,t,x.kb);
            }
        }
        Live* r=x.key<0?nullptr:&live[x.key];
        if(r&&r->end>now){
            s.merged++;
            if(!r->at[d])r->at[d]=send(r->v,d,max(t,r->end),x.kb);
            return max(t,r->at[d]);
        }
        int v=-1;
        i64 pred=earliest(a,d,t,x.kb,v);
        assert(v>=0);
        i64 begin=max(cpu[v],t); s.queue+=begin-t;
        cpu[v]=begin+work[a][v];
        s.base+=env.work[a];
        i64 finish=send(v,d,cpu[v],x.kb);
        assert(finish==pred);
        if(r){r->v=v;r->end=cpu[v];r->at.fill(0);r->at[d]=finish;}
        return finish;
    }
    void start(i64 writes,i64 boundary,const array<i64,10>&volume){
        s=Stats{};
        if(mode==MERGE)return;
        s.writes=writes;
        for(int d=0;d<10;d++)if(volume[d]){
            i64 begin=boundary;
            for(int v=0;v<10;v++)if(v!=d)begin=max(begin,wire[v][d]);
            published[d]=begin+volume[d]*8;
            assert(published[d]<boundary+FRAME);
            for(int v=0;v<10;v++)if(v!=d)wire[v][d]=published[d];
        }
    }
    void frame(const vector<InputEx>& xx,vector<uint8_t>& flags,bool measured){
        for(size_t j=0;j<xx.size();j++){
            const auto &x=xx[j];
            i64 f=job(x);
            i64 delay=f-x.at;assert(delay>=0);
            s.n++;s.us+=delay;
            if(f<=x.h.due){flags[j]|=1u<<mode;s.on++;s.margin+=f+10>x.h.due;}
            if(measured)hist[min<size_t>((delay+50)/100,hist.size()-1)]++;
        }
        assert(s.hits<=s.queries&&s.queries<=s.n&&s.hits+s.merged<=s.n);
        assert(s.search==(mode==FREE?0:s.queries*25));
        if(measured)total.add(s);
    }
    double p95()const{
        i64 n=0;
        for(size_t i=0;i<hist.size();i++)if((n+=hist[i])>total.n*.95){assert(i<hist.size()-1);return i/10.;}
        throw runtime_error("empty delay histogram");
    }
};
struct Output {
    ofstream perf,pairs,frames;
    Output(const string& d,int seed){
        string ext="_"+to_string(seed)+".csv";
        perf.open(d+"/cache"+ext);pairs.open(d+"/cachepairs"+ext);frames.open(d+"/cacheframes"+ext);
        assert(perf&&pairs&&frames);
        perf<<setprecision(13)<<"seed,env,method,hash,n,on_time,queries,hits,local_hits,probes,merged,base_mc,search_mc,tx_kb,write_kb,mean_ms,p95_ms,mean_queue_ms,mean_query_wait_ms,gate_ns,margin\n";
        pairs<<"seed,env,new,reference,n,rescued,harmed,net\n";
        frames<<"seed,env,frame,method,hash,n,on_time,queries,hits,probes,merged,write_kb,base_mc,search_mc,tx_kb\n";
    }
};
void run(const BEnv& e,Output& out,int pct,bool shared,int nf){
    string name=pct<0?"Bswitch":"B"+to_string(pct);
    if(shared)name+="_shared";
    const int count=(!shared&&(pct==80||pct==20||pct<0))?6:5;
    BStream str(e,pct,75);
    RNG probes(40013ULL+e.seed);
    vector<Policy> p;p.reserve(count);
    for(int j=0;j<count;j++) p.emplace_back(e,j);
    vector<InputEx> jobs;
    vector<uint8_t> flags;
    vector<uint16_t> old;
    array<i64,64> masks{};
    u64 hash=1469598103934665603ULL;
    for(int f=1;f<=nf;f++){
        if(pct<0)str.pct=(f>=17&&f<=32)?20:80;
        if(shared)old=str.cache;
        str.next(f);
        array<i64,10> volume{};
        if(shared){
            for(int k=0;k<e.total;k++)
                for(unsigned b=str.cache[k]&~old[k];b;b&=b-1)volume[__builtin_ctz(b)]+=e.size[k];
            assert(accumulate(volume.begin(),volume.end(),0LL)==str.written);
        }
        for(auto &u:p)u.start(str.written,(f-1)*FRAME,volume);
        jobs.clear();
        for(auto &x:e.frames[f]){
            int k=str.get(x);
            i64 now=divideup(x.stamp,10000)*10000;
            i64 due=x.stamp+3*p[0].work[x.app][x.site]/2;
            uint16_t mask=k<0?0:str.cache[k];
            uint16_t keep=shared&&k>=0?old[k]:mask;
            jobs.push_back({{now,due,x.site,x.app},x.stamp,k,k<0?200:e.size[k],mask,keep,ur(probes)<1./PROBE_INTERVAL});
        }
        mix(hash,str.fingerprint);
        flags.assign(jobs.size(),0);
        for(auto &u:p){
            u.frame(jobs,flags,f>4);
            auto &s=u.s;
            out.frames<<e.seed<<','<<name<<','<<f<<','<<names[u.mode]<<','<<str.fingerprint<<','<<s.n<<','<<s.on<<','<<s.queries<<','<<s.hits<<','<<s.probes<<','<<s.merged<<','<<s.writes<<','<<s.base<<','<<s.search<<','<<s.tx<<'\n';
        }
        if(f>4)for(auto mask:flags)masks[mask]++;
    }
    for(auto &u:p){
        auto &s=u.total;
        i64 total=0;
        for(int i=0;i<64;i++)if(i&(1<<u.mode))total+=masks[i];
        assert(total==s.on&&s.n==accumulate(masks.begin(),masks.end(),0LL));
        if(u.mode==HISTORY||u.mode==ADAPT||u.mode==LAG)assert(s.probes==p[HISTORY].total.probes&&s.queries>=s.probes);
        out.perf<<e.seed<<','<<name<<','<<names[u.mode]<<','<<hash<<','<<s.n<<','<<s.on<<','<<s.queries<<','<<s.hits<<','<<s.local<<','<<s.probes<<','<<s.merged<<','<<s.base<<','<<s.search<<','<<s.tx<<','<<s.writes<<','<<s.us/(1000.*s.n)<<','<<u.p95()<<','<<s.queue/(1000.*s.n)<<','<<s.searchqueue/(1000.*max(s.queries,1LL))<<','<<s.gate/(double)max(1LL,s.nsamples)<<','<<s.margin<<'\n';
    }
    for(auto [m,r]:comps)if(m<count){
        i64 won=0,lost=0;
        for(int i=0;i<64;i++){
            bool a=i&(1<<m),b=i&(1<<r);
            if(a&&!b)won+=masks[i];
            if(b&&!a)lost+=masks[i];
        }
        assert(won-lost==p[m].total.on-p[r].total.on);
        out.pairs<<e.seed<<','<<name<<','<<names[m]<<','<<names[r]<<','<<p[m].total.n<<','<<won<<','<<lost<<','<<won-lost<<'\n';
    }
    cout<<name<<" n="<<p[0].total.n<<" adaptive="<<p[ADAPT].total.on<<endl;
}
}
int main(int argc,char**argv){
    if(argc<3)return 2;
    int seed=stoi(argv[1]),nf=argc>3?stoi(argv[3]):48;
    assert(nf>=5&&nf<=48);
    fs::create_directories(argv[2]);
    Output out(argv[2],seed);
    BEnv e(seed,nf);
    for(int pct:{0,20,50,80,100,-1})run(e,out,pct,false,nf);
    for(int pct:{20,80})run(e,out,pct,true,nf);
    out.frames.close();out.perf.close();out.pairs.close();
    assert(out.perf&&out.frames&&out.pairs);
}
