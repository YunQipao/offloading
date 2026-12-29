#pragma once
// One single-threaded worker process per logical station. Workers do not
// pre-load a corpus or receive oracle outputs. IPC carries every input.
#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <list>
#include <limits>
#include <memory>
#include <numeric>
#include <random>
#include <set>
#include <sstream>
#include <vector>
#include <string>
#include <cstring>
#include <bzlib.h>
#include <zlib.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <sched.h>
#include <sys/wait.h>
#include <poll.h>
#ifdef NDEBUG
#error Preserve all assertions
#endif
namespace live9 {
using namespace std;
using T=long long;
constexpr int N=10,K=52,B=65536,chunk=4096;
constexpr int limit=96000;
constexpr T period=120000,ttl=240000,wait_us=40000;
using Bytes=vector<char>;
using Clock=chrono::steady_clock;
using RNG=mt19937_64;
int draw(RNG&g,int low,int high){return uniform_int_distribution<int>(low,high)(g);}
T ns(){return chrono::duration_cast<chrono::nanoseconds>(Clock::now().time_since_epoch()).count();}
T cpu(){
    timespec a{};assert(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&a));
    return a.tv_sec*1000000000LL+a.tv_nsec;
}
void pin(int v){
    cpu_set_t mask;
    int start=getenv("FIRST_CORE")?stoi(getenv("FIRST_CORE")):0;
    if(start<0)return;
    CPU_ZERO(&mask);CPU_SET(start+v,&mask);
    assert(!sched_setaffinity(0,sizeof mask,&mask));
}
struct Data {
    Bytes z;T eta=0,ready=-1;
    Data()=default;
    explicit Data(Bytes&& b):z(std::move(b)),ready(0){}
};
using Ref=shared_ptr<Data>;
array<Ref,K> input;
array<Bytes,K> expected;
array<T,K> cost,lookup;
array<uint32_t,K> fingerprints;
Bytes compress_block(Bytes& b){
    assert(b.size()==B);
    Bytes z(2*B);unsigned n=z.size();
    assert(BZ2_bzBuffToBuffCompress(z.data(),&n,b.data(),B,1,0,30)==BZ_OK);
    assert(n>0&&n<=z.size());z.resize(n);return z;
}
uint32_t version(const Bytes& b){
    // A real version check with fixed, repeated hashing cost. Key identity is
    // defined by the immutable corpus index, not by the CRC alone.
    uLong x=crc32(0,Z_NULL,0);
    for(int i=0;i<5;i++)x=crc32(x,reinterpret_cast<const Bytef*>(b.data()),b.size());
    return x;
}
void send_all(int fd,const void* p,size_t n){
    for(auto s=(const char*)p;n;){
        ssize_t z=send(fd,s,n,0);
        if(z<0&&errno==EINTR)continue;
        assert(z>0);n-=z;s+=z;
    }
}
void recv_all(int fd,void* p,size_t n){
    for(auto s=(char*)p;n;){
        ssize_t z=recv(fd,s,n,0);
        if(z<0&&errno==EINTR)continue;
        assert(z>0);n-=z;s+=z;
    }
}
struct Header{int kind,k,len;T spent;uint32_t crc;};
void loop(int fd){
    Bytes b(B);
    for(;;){
        Header h{};recv_all(fd,&h,sizeof h);if(h.kind<0)_exit(0);
        assert(h.len==B);recv_all(fd,b.data(),B);
        T at=cpu();Bytes z;
        if(h.kind==1)h.crc=version(b);
        else {assert(h.kind==0);z=compress_block(b);}
        h.spent=cpu()-at;h.len=z.size();
        send_all(fd,&h,sizeof h);send_all(fd,z.data(),z.size());
    }
}
struct Worker{
    int fd;pid_t pid;
    void start(int v){
        int p[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,p));
        pid=fork();assert(pid>=0);
        if(!pid){
            close(p[0]);
            for(int x=3;x<p[0];x++)close(x);
            pin(v);loop(p[1]);_exit(1);
        }
        fd=p[0];close(p[1]);
    }
    void finish(){
        Header h{-1};send_all(fd,&h,sizeof h);int status;
        assert(waitpid(pid,&status,0)==pid&&WIFEXITED(status)&&!WEXITSTATUS(status));
        close(fd);
    }
};
struct Socket{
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
};
array<Worker,N> worker;
array<Socket,N> socket_at;
void calibrate(const string& file,ostream& out){
    ifstream f(file,ios::binary);assert(f);
    out<<"key,input_bytes,result_bytes,cpu_us,version_us\n";
    for(int k=0;k<K;k++){
        Bytes src(B);f.read(src.data(),src.size());assert(f);
        expected[k]=compress_block(src);
        unsigned n=B;Bytes plain(B);
        assert(BZ2_bzBuffToBuffDecompress(plain.data(),&n,expected[k].data(),expected[k].size(),0,0)==BZ_OK);
        assert(n==B&&plain==src);
        fingerprints[k]=version(src);
        array<T,7> exec{},ask{};
        for(int i=0;i<7;i++){
            auto a=cpu();auto z=compress_block(src);exec[i]=cpu()-a;assert(z==expected[k]);
            a=cpu();auto check=version(src);ask[i]=cpu()-a;assert(check==fingerprints[k]);
        }
        sort(exec.begin(),exec.end());sort(ask.begin(),ask.end());
        cost[k]=(exec[3]+999)/1000;lookup[k]=(ask[3]+999)/1000;
        assert(cost[k]>0&&lookup[k]>0);
        out<<k<<','<<B<<','<<expected[k].size()<<','<<cost[k]<<','<<lookup[k]<<'\n';
        input[k]=make_shared<Data>(std::move(src));
    }
}
}
