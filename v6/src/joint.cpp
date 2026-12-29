#include "engine.hpp"
void run_input(int seed,const string& dir,string env,int bw){
    RNG g(201166+seed),qgen(1899+seed),probes(982141+seed),shift(996633+seed),arrivals(914123+seed);

    Net n; n.B=true;n.nodes=10;n.mbps=bw;n.shared=true;
    for(int v=0;v<10;v++){n.mhz[v]=ui(g,3000,7500);n.prop[v]=ui(g,10000,30000);}
    six::Panel run(seed,dir,env+"_"+to_string(bw),n,env=="j_batch"?2*SECOND:SECOND/5);
    constexpr int K=125;
    int mc[K],kb[K],rank[K];
    for(int k=0;k<K;k++){mc[k]=ui(g,200,600);kb[k]=ui(g,140,260);rank[k]=k;}
    bool batch=env=="j_batch";
    for(int h=-2;h<24;h++){
        for(int cluster=0;cluster<5;cluster++)for(int i=0;i<((h==8||h==16)?6:1);i++){
            int j=25*cluster;swap(rank[j+ui(shift,0,4)],rank[j+ui(shift,5,24)]);
        }
        int p=!batch&&h>=8&&h<16?20:80;
        for(int w=0;w<12;w++){
            int index=(h+2)*12+w;
            int pieces=batch?1:10;
            int size=20;
            if(env=="j_burst")size=w==0?74:11;
            if(env=="j_dense")size=w<6?43:6;
            vector<Jobs> groups(pieces);
            for(int j=0;j<size;j++){
                int part=ui(arrivals,0,pieces-1);
                Job x{};x.at=index*2*SECOND+part*(2*SECOND/pieces);
                int cls=ui(qgen,0,4);x.app=ui(qgen,0,4);x.dst=cls+x.app;
                x.n=ui(qgen,6,10);array<bool,25> taken{};
                for(int z=0;z<x.n;z++){
                    int pos;
                    do{pos=min(24,int(pow(26.,ur(qgen)))-1);}while(taken[pos]);
                    taken[pos]=true;
                    int k=rank[cls*25+pos];
                    bool stable=ui(qgen,1,100)<=p;
                    int key=stable?k:(index+1)*K+k;
                    x.b[z]={key,mc[k],kb[k],0,ur(probes)<.025};
                    x.mc+=mc[k];
                }
                int tier=ui(qgen,0,2);x.due=x.at+n.cpu(x.mc,x.dst)*(11+4*tier)/10;
                groups[part].push_back(x);
            }
            for(auto& jobs:groups)if(!jobs.empty()){
                run.feed6(jobs,jobs.front().at,h>=0);
            }
        }
    }
    run.end6();
}

int main(int argc,char**argv){
    assert(argc>=3);
    int seed=stoi(argv[1]);string dir=argv[2];
    for(int bw:{5,10,25,100})if(argc==3||bw==stoi(argv[3]))
       for(string e:{"j_burst","j_dense","j_stream","j_batch"})run_input(seed,dir,e,bw);
}
