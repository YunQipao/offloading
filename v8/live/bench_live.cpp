// Cold simultaneous requests for actual independently compressed file chunks.
// One single-threaded process per worker; loopback TCP at each receiver.
#include "controller.hpp"
#include "choice8.hpp"
#include "amadeo8.hpp"
#include <bzlib.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <sys/wait.h>
#include <thread>
#include <future>
#include <mutex>
#include <condition_variable>
#include <sstream>
#ifdef NDEBUG
#error "Keep assertions enabled for IPC and output validation."
#endif

namespace measured {
constexpr int N=10, bytes=65536, K=52, J=12, H=4;
constexpr int units=50000; // scaling factor for converting measured service times to integer work
using Bytes=vector<char>;
array<Bytes,K> inputs;
array<Block,K> costs;
using Id=pair<int,int>; // key, node
struct Todo{int k,v,d,j; i64 position;};
struct Plan{
    array<vector<Id>,N> tasks; // sorted per CPU before dispatch
    array<vector<Todo>,N> tx;
    int copies=0,tests=0;
    i64 ns=0;
};
i64 cpu_ns(){
    timespec ts{};
    assert(clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&ts)==0);
    return ts.tv_sec*1000000000LL+ts.tv_nsec;
}
Bytes pack(int k){
    Bytes z(2*bytes);
    unsigned n=z.size();
    int rc=BZ2_bzBuffToBuffCompress(z.data(),&n,inputs[k].data(),bytes,1,0,30);
    assert(rc==BZ_OK&&n>0);z.resize(n);
    return z;
}
void verify(int k,const Bytes &z){
    Bytes plain(bytes);unsigned n=bytes;
    int rc=BZ2_bzBuffToBuffDecompress(plain.data(),&n,const_cast<char*>(z.data()),z.size(),0,0);
    assert(rc==BZ_OK && n==bytes && plain==inputs[k]);
}
void send_all(int fd,const void* p,size_t n){
    for(auto s=(const char*)p;n>0;){
        ssize_t m=send(fd,s,n,0);
        if(m<0&&errno==EINTR)continue;
        assert(m>0);s+=m;n-=m;
    }
}
void recv_all(int fd,void* p,size_t n){
    for(auto s=(char*)p;n>0;){
        ssize_t m=recv(fd,s,n,0);
        if(m<0&&errno==EINTR)continue;
        assert(m>0);s+=m;n-=m;
    }
}
struct Header{int k,n; i64 cpu;};
void worker(int fd){
    for(;;){
        int k;recv_all(fd,&k,sizeof k);
        if(k<0)_exit(0);
        assert(k<K);
        auto start=cpu_ns();auto z=pack(k);
        Header h{k,int(z.size()),cpu_ns()-start};
        send_all(fd,&h,sizeof h);
        send_all(fd,z.data(),z.size());
    }
}
struct Process{
    int fd=-1; pid_t pid=-1;
    void launch(){
        int p[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,p));
        pid=fork();assert(pid>=0);
        if(!pid){
            close(p[0]);
            // Drop all previously forked workers' descriptors in this child.
            for(int f=3;f<p[0];f++) if(f!=p[1])close(f);
            worker(p[1]);_exit(1);
        }
        fd=p[0];close(p[1]);
    }
    void finish(){
        int stop=-1; send_all(fd,&stop,sizeof stop);
        int status;assert(waitpid(pid,&status,0)==pid&&WIFEXITED(status)&&!WEXITSTATUS(status));
        close(fd);
    }
};
struct Downlink{
    int tx,rx;
    void connect_local(){
        int s=socket(AF_INET,SOCK_STREAM,0);assert(s>=0);
        sockaddr_in a{};a.sin_family=AF_INET;a.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        socklen_t sz=sizeof a;
        assert(!::bind(s,(sockaddr*)&a,sz)&&!listen(s,1)&&!getsockname(s,(sockaddr*)&a,&sz));
        tx=socket(AF_INET,SOCK_STREAM,0);assert(tx>=0);
        assert(!connect(tx,(sockaddr*)&a,sz));
        rx=accept(s,nullptr,nullptr);assert(rx>=0);close(s);
        int on=1;assert(!setsockopt(tx,IPPROTO_TCP,TCP_NODELAY,&on,sizeof on));
    }
    Bytes dispatch(const Bytes& data,int mbps){
        Bytes answer(data.size());
        auto at=Clock::now();
        for(size_t i=0;i<data.size();i+=4096){
            size_t m=min(size_t(4096),data.size()-i);
            this_thread::sleep_until(at+chrono::nanoseconds(divideup((i+m)*8000LL,mbps)));
            send_all(tx,data.data()+i,m);recv_all(rx,answer.data()+i,m);
        }
        return answer;
    }
};
array<Process,N> workers;
array<Downlink,N> lanes;
array<Bytes,K> gold;
void calibrate(ostream& f){
    f<<"key,raw_bytes,payload_bytes,mc,median_cpu_us\n";
    for(int k=0;k<K;k++){
        gold[k]=pack(k);verify(k,gold[k]);vector<i64> times;
        for(int i=0;i<5;i++){
            auto start=cpu_ns();auto z=pack(k);
            times.push_back(cpu_ns()-start);assert(z==gold[k]);
        }
        sort(times.begin(),times.end());
        int mc=int(llround(times[2]*units/1e9));
        costs[k]={k,mc,int(divideup(gold[k].size(),1000)),0,false};
        assert(mc>0);
        f<<k<<","<<bytes<<","<<gold[k].size()<<","<<mc<<","<<times[2]/1000.<<"\n";
    }
}
Jobs workload(int seed,bool shared,const Net& net){
    RNG rng(265901+seed);
    vector<int> keys(K),dst(N);iota(keys.begin(),keys.end(),0);iota(dst.begin(),dst.end(),0);
    shuffle(dst.begin(),dst.end(),rng);shuffle(keys.begin(),keys.end(),rng);
    vector<vector<int>> pools(N,vector<int>(keys.begin(),keys.begin()+14));
    for(auto& p:pools)shuffle(p.begin(),p.end(),rng);
    Jobs q;
    for(int i=0;i<J;i++){
        Job a{};a.at=0;a.n=H;a.app=i%5;a.dst=dst[i%6];
        for(int b=0;b<H;b++){
            int k=shared?pools[a.dst].at((i/6)*H+b):keys.at(i*H+b);
            a.b[b]=costs[k];a.mc+=costs[k].mc;
        }
        a.due=net.cpu(a.mc,a.dst)*(11+4*ui(rng,0,2))/10;
        q.push_back(a);
    }
    return q;
}
Plan propose(const string& name,Jobs& q,const Net& net,int seed){
    Plan p;
    auto begin=Clock::now();
    if(name=="amadeo"){
        Amadeo8 a(net,seed,3600);
        a.skip_empty=true;
        a.batch(q,0,200000);
        p.ns=elapsed_ns(begin);
        assert(a.stats.queries==0);
        map<Id,int> wire;
        for(auto item:a.last_wire)wire.emplace(item,wire.size()+1);
        map<int,int> src;
        int index=0;
        for(auto [k,v]:a.last_plan){
            assert(k>=0&&k<K&&v>=0&&v<N && !src.count(k));
            src[k]=v;p.tasks[v].push_back({index++,k});
            for(int j=0;j<J;++j)for(int b=0;b<H;b++)if(q[j].b[b].key==k){
                int d=q[j].dst;p.tx[d].push_back({k,v,d,j,d==v?0:wire.at({k,d})});
            }
        }
    }else{
        Online<N> w(net,make8(name));
        auto info=w.run(q,0,200000,true);
        p.ns=elapsed_ns(begin);p.copies=info.score.opens;p.tests=info.tries;
        i64 total=0;
        for(auto& entry:w.st.live){
            for(auto source:{entry.root,entry.copy})if(source.node>=0){
                p.tasks[source.node].push_back({int(source.start),entry.key});
                total+=costs[entry.key].mc;
            }
        }
        assert(total==info.score.base+info.score.extra);
        i64 wire=0;
        for(int j=0;j<J;j++)for(int b=0;b<H;b++){
            int k=q[j].b[b].key,d=q[j].dst;
            auto x=w.st.get(k,false);assert(x);
            bool use=x->copy.node>=0&&x->copy.arrival[d];
            auto &s=use?x->copy:x->root;
            assert(s.arrival[d]>0&&(!use||x->root.arrival[d]==0));
            p.tx[d].push_back({k,s.node,d,j,s.arrival[d]});
            if(s.node!=d)wire+=costs[k].kb;
        }
        assert(wire==info.score.tx);
    }
    for(auto& tasks:p.tasks)sort(tasks.begin(),tasks.end());
    for(auto& lane:p.tx)stable_sort(lane.begin(),lane.end(),[](auto&a,auto&b){return a.position<b.position;});
    return p;
}
struct Payload{
    Bytes z;
    mutex lock;
    condition_variable ready;
    i64 us=0;
    void commit(Bytes obj,i64 time){
        {lock_guard<mutex> hold(lock);z=std::move(obj);us=time;}
        ready.notify_all();
    }
    void wait(){
        unique_lock<mutex> hold(lock);
        ready.wait(hold,[&]{return !z.empty();});
    }
};
struct Stats{
    int count=0,links=0;
    i64 cpu=0,network=0;
    array<i64,J> finish{};
};
void play(ostream& out,int seed,int ord,const string& name,Jobs q,const Net& net,bool shared){
    Stats s;
    array<array<Payload,N>,K> results;
    vector<thread> readers,receivers;
    array<i64,N> time{},wire{};
    auto start=Clock::now();auto plan=propose(name,q,net,seed);
    set<Id> allocated;set<Id> consumer;
    for(int v=0;v<N;v++)for(auto [pos,k]:plan.tasks[v]){
        assert(allocated.insert({k,v}).second);s.count++;
        send_all(workers[v].fd,&k,sizeof k);
    }
    for(int v=0;v<N;v++)if(!plan.tasks[v].empty())readers.emplace_back([&,v](){
        for(auto [pos,k]:plan.tasks[v]){
            Header h;recv_all(workers[v].fd,&h,sizeof h);
            assert(h.k==k&&h.n==int(gold[k].size())&&h.cpu>0);
            Bytes z(h.n);recv_all(workers[v].fd,z.data(),z.size());
            time[v]+=h.cpu;
            assert(z==gold[k]);
            results[k][v].commit(std::move(z),elapsed_ns(start)/1000);
        }
    });
    for(int d=0;d<N;d++){
        for(auto a:plan.tx[d]){
            assert(allocated.count({a.k,a.v})&&consumer.insert({a.k,d}).second);
            s.links+=a.v!=d;
        }
        if(!plan.tx[d].empty())receivers.emplace_back([&,d](){
            // Each job belongs to exactly one destination: no concurrent writes to the same job.
            for(auto a:plan.tx[d]){
                auto& x=results[a.k][a.v];x.wait();
                auto done=x.us;
                if(a.v!=d){
                    Bytes z=lanes[d].dispatch(x.z,net.mbps);wire[d]+=z.size();
                    assert(z==gold[a.k]);done=elapsed_ns(start)/1000;
                }
                s.finish[a.j]=max(s.finish[a.j],done);
            }
        });
    }
    assert(consumer.size()==J*H);
    for(auto& t:readers)t.join();
    for(auto& t:receivers)t.join();
    auto elapsed=elapsed_ns(start);
    s.cpu=accumulate(time.begin(),time.end(),0LL);
    s.network=accumulate(wire.begin(),wire.end(),0LL);
    assert(s.cpu>0);
    // Fingerprint deployed placement and each CPU and NIC order, excluding estimates.
    u64 signature=1469598103934665603ULL;
    for(int v=0;v<N;v++){
        mix(signature,1000+v);
        for(auto [pos,k]:plan.tasks[v])mix(signature,k);
        mix(signature,2000+v);
        for(auto a:plan.tx[v])if(a.d!=a.v)mix(signature,100*a.v+a.k);
    }
    out<<seed<<","<<shared<<","<<net.mbps<<","<<ord<<","<<name<<","<<plan.tests<<","<<plan.copies<<","<<s.count<<","<<s.links<<","<<s.network<<","<<s.cpu<<","<<plan.ns<<","<<elapsed<<","<<signature;
    for(int j=0;j<J;++j){
        assert(s.finish[j]>0);
        out<<","<<s.finish[j];
    }
    out<<"\n";out.flush();assert(out);
}
}
int main(int argc,char**argv){
    using namespace measured;
    assert(argc==5);
    int first=stoi(argv[2]),rounds=stoi(argv[3]);
    ifstream in(argv[1],ios::binary);
    for(auto& x:inputs){x.resize(bytes);in.read(x.data(),bytes);assert(in);}
    string dir=argv[4];
    ofstream clockfile(dir+"/calibration.csv"),out(dir+"/trials.csv"),jobs(dir+"/requests.csv");
    assert(clockfile&&out&&jobs);
    for(auto& w:workers)w.launch();
    for(auto& lane:lanes)lane.connect_local();
    calibrate(clockfile);clockfile.close();
    jobs<<"seed,shared,job,dst,due_us,key0,key1,key2,key3\n";
    out<<"seed,shared,mbps,order,method,tests,copies,compressions,remote,bytes,cpu_ns,plan_ns,wall_ns,plan_hash";
    for(int j=0;j<J;j++)out<<",job"<<j<<"_us";
    out<<"\n";
    RNG order(102791);vector<string> methods{"pace","eco","greedy","edf","none","amadeo"};
    for(int seed=first;seed<first+rounds;++seed){
        vector<pair<int,int>> cases{{0,8},{1,8},{0,80},{1,80}};
        shuffle(cases.begin(),cases.end(),order);
        for(auto [shared,mbps]:cases){
            Net net;net.B=true;net.shared=true;net.nodes=N;net.mbps=mbps;
            net.mhz.fill(units);net.prop.fill(0);
            auto q=workload(seed,shared,net);
            if(mbps==8)for(int j=0;j<J;j++){
                jobs<<seed<<","<<shared<<","<<j<<","<<q[j].dst<<","<<q[j].due;
                for(int b=0;b<H;b++)jobs<<","<<q[j].b[b].key;
                jobs<<"\n";
            }
            shuffle(methods.begin(),methods.end(),order);
            for(int i=0;i<int(methods.size());i++)play(out,seed,i,methods[i],q,net,shared);
        }
        cerr<<seed<<" complete\n";
    }
    for(auto& w:workers)w.finish();
}
