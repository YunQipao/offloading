#pragma once
#include "common.hpp"
#include "dgma/rule.hpp"
#include <fstream>
#include <cstdlib>
#include <stdexcept>

namespace dgma {
constexpr int H=16;
struct Reader {
    std::ifstream in;
    explicit Reader(const char *path):in(path,std::ios::binary) {
        char tag[8];
        if(!in.read(tag,8)||std::string(tag,8)!="DGMAv801")throw std::runtime_error("missing/invalid DGMA policy "+std::string(path));
    }
    template<class T> void read(T& target) {
        if(!in.read(reinterpret_cast<char*>(&target),sizeof target))throw std::runtime_error("incomplete DGMA policy");
    }
    void end(){
        if(in.peek()!=EOF)throw std::runtime_error("unexpected DGMA policy trailer");
    }
};

using State=std::array<float,H>;
inline float dot(const float* a,const float* b,int n){
    float x=0;
    for(int i=0;i<n;i++)x+=a[i]*b[i];
    return x;
}
struct Cell {
    float wi[H*3][H],wh[H*3][H],bi[H*3],bh[H*3];
    void load(Reader& r){
        r.read(wi);r.read(wh);r.read(bi);r.read(bh);
    }
    State operator()(const State& msg,const State& prev) const {
        auto input=[&](int i){return bi[i]+dot(wi[i],msg.data(),H);};
        auto hidden=[&](int i){return bh[i]+dot(wh[i],prev.data(),H);};
        auto sigmoid=[&](int i){return 1.f/(1.f+std::exp(-input(i)-hidden(i)));};
        State h;
        for(int i=0;i<H;i++){
            float r=sigmoid(i),z=sigmoid(i+H);
            float x=std::tanh(input(i+H*2)+r*hidden(i+H*2));
            h[i]=(1.f-z)*x+z*prev[i];
        }
        return h;
    }
};
struct Graph {
    float initial[H][2],bias[H],priority[H],att[2][H*2+1];
    Cell cell[2];
    float readout[H][3*H],offset[H];
    void load(Reader& r){
        r.read(initial);r.read(bias);r.read(priority);r.read(att);
        for(auto &c:cell)c.load(r);
        r.read(readout);r.read(offset);
    }
    void forward(const float* x,float* out,int n)const {
        assert(n>0&&n<=K);
        State block[K],sink,source;
        float layers[3*H];
        for(int i=0;i<H;i++)layers[i]=source[i]=sink[i]=std::tanh(bias[i]);
        for(int k=0;k<n;k++)for(int i=0;i<H;i++)
            block[k][i]=std::tanh(bias[i]+initial[i][0]*x[k]+initial[i][1]*x[k+10]+priority[i]*x[k+20]);
        for(int l=0;l<2;l++){
            sink=cell[l](State{},sink);
            float alpha[K],peak=-1e30f,den=0,query=dot(att[l],source.data(),H);
            for(int k=0;k<n;k++){
                block[k]=cell[l](sink,block[k]);
                alpha[k]=query+dot(att[l]+H,block[k].data(),H)+x[k+10]*att[l][2*H];
                peak=std::max(peak,alpha[k]);
            }
            State message{};
            for(int k=0;k<n;k++)den+=(alpha[k]=std::exp(alpha[k]-peak));
            for(int k=0;k<n;k++)for(int i=0;i<H;i++)message[i]+=block[k][i]*(alpha[k]/den);
            source=cell[l](message,source);
            std::copy(source.begin(),source.end(),layers+H*(l+1));
        }
        for(int i=0;i<H;i++)out[i]=offset[i]+dot(layers,readout[i],3*H);
    }
};

template<int IN,int OUT>struct Layer {
    float weight[N][IN][OUT],bias[N][OUT];
    void load(Reader& r){r.read(weight);r.read(bias);}
    void forward(int agent,const float* x,float* y) const {
        std::copy_n(bias[agent],OUT,y);
        for(int i=0;i<IN;i++)if(x[i]!=0.f){
            float v=x[i];
            auto row=weight[agent][i];
            for(int j=0;j<OUT;j++)y[j]+=v*row[j];
        }
        for(int j=0;j<OUT;j++){
            if constexpr(OUT==A)y[j]=std::tanh(y[j]);
            else y[j]=std::max(0.f,y[j]);
        }
    }
};

struct Network{
    Graph graph;
    Layer<D+H,512> l1;
    Layer<512,256> l2;
    Layer<256,A> l3;
    explicit Network(const char *file){
        Reader r(file);
        graph.load(r);l1.load(r);l2.load(r);l3.load(r);r.end();
    }
    void forward(int d,const float* x,float* a)const{
        float z[D+H],u[512],v[256];
        int n=std::lround(x[73]*10);
        std::copy_n(x,D,z);
        graph.forward(x,z+D,n);
        l1.forward(d,z,u);l2.forward(d,u,v);l3.forward(d,v,a);
        for(int k=n;k<K;k++){
            a[100+k]=0;
            std::fill_n(a+k*N,N,0.f);
        }
    }
};
inline const Network& policy(){
    const char *f=std::getenv("DGMA_WEIGHTS");
    static const Network p(f?f:"src/dgma/actor.bin");
    return p;
}
}

struct DGMA8 : Common {
    bool raw=true;
    const dgma::Network& model;
    DGMA8(const Net& n,int seed,int cap):Common(n,seed,cap),model(dgma::policy()){}
    void batch(const Jobs& jobs,i64 t,i64 /*step*/){
        if(jobs.empty())return;
        double hz[10];
        for(int i=0;i<10;i++)hz[i]=net.mhz[i];
        std::array<std::deque<size_t>,10> waiting;
        std::vector<i64> finish(jobs.size(),t);
        for(size_t i=0;i<jobs.size();i++){
            assert(jobs[i].at<=t&&jobs[i].n>0&&jobs[i].n<=10);
            waiting[jobs[i].dst].push_back(i);
        }
        size_t seen=0;
        while(seen<jobs.size()){
            int idx[10]{};
            double free_in[10];
            float action[10*dgma::A]{};
            dgma::Request req[10];
            for(int d=0;d<10;d++)free_in[d]=std::max(0LL,cpu[d]-t)*1e-6;
            for(int d=0;d<10;d++)if(!waiting[d].empty()){
                idx[d]=int(waiting[d].front());waiting[d].pop_front();seen++;
                const auto& j=jobs[idx[d]];
                auto &r=req[d];
                r.n=j.n;r.due=(j.due-t)*1e-6;
                for(int k=0;k<j.n;k++){r.mc[k]=j.b[k].mc;r.kb[k]=j.b[k].kb;}
                float x[dgma::D];
                r.observation(x,d,hz,free_in,std::max(0LL,lane[d]-t)*1e-6,net.prop[d]*1e-6,net.mbps,raw);
                model.forward(d,x,action+d*dgma::A);
            }
            dgma::schedule(req,action,raw,[&](int d,int k,int v,bool commit){
                auto &b=jobs[idx[d]].b[k];
                i64 end=std::max(cpu[v],t)+net.cpu(b.mc,v);
                i64 eta=v==d?end:std::max(lane[d],end)+net.wire(b.kb)+net.prop[d];
                if(commit){
                    stats.base_mc+=b.mc;stats.offsite+=v!=d;
                    i64 real=send(v,d,compute(v,t,b.mc),b.kb);
                    assert(real==eta);
                    finish[idx[d]]=std::max(finish[idx[d]],real);
                }
                return (eta-t)*1e-6;
            });
        }
        for(size_t i=0;i<jobs.size();i++)record(jobs[i],finish[i]);
    }
    void drain(){}
};
