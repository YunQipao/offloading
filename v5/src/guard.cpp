// Guard isolation: the arrival streams reproduce v4 X/Y/Z and H generators.
// No paid lookup or cache placement in any arm. Distinct versions remain
// eligible for in-flight coalescing within their own version only.
#include "replay.hpp"
#include <sstream>

namespace g5 {
vector<Config> arms(){
    return {
        {"merge",0,0,false}, {"old",0,2,true}, {"open",0,2,false},
        {"new",0,2,true,true,true,1}, {"first",0,3,true,true,true,1},
        {"fixed",0,2,true,true,true,2}, {"cpu",0,2,true,true,true,3}
    };
}
array<double,24> load(int seed){
    const char* file=seed<7300?"data/days.csv":seed<7400?"data/new.csv":"data/third.csv";
    ifstream in(file);
    string line;
    while(getline(in,line)){
        replace(line.begin(),line.end(),',',' ');
        istringstream row(line); int s,day; string date;
        if(!(row>>s)||s!=seed)continue;
        array<double,24> a{};
        row>>date>>day;
        for(double& x:a){row>>x;assert(x>0);x/=143.79444765760556;}
        return a;
    }
    throw runtime_error("Missing daily series "+to_string(seed));
}
void run_input(int seed,const string& dir,string env,bool external=false){
    RNG g(201166+seed),qgen(1899+seed),probes(982141+seed),shift(996633+seed),arrivals(914123+seed);
    auto curve=external?load(seed):array<double,24>{};
    Net n; n.B=true;n.nodes=10;n.mbps=10;
    for(int v=0;v<10;v++){n.mhz[v]=ui(g,3000,7500);n.prop[v]=ui(g,10000,30000);}
    Replay run(seed,dir,env,n,arms());
    constexpr int K=125;
    int mc[K],kb[K],rank[K];
    for(int k=0;k<K;k++){mc[k]=ui(g,200,600);kb[k]=ui(g,140,260);rank[k]=k;}
    bool batch=env=="g_batch";
    for(int h=-2;h<24;h++){
        for(int cluster=0;cluster<5;cluster++)for(int i=0;i<((h==8||h==16)?6:1);i++){
            int j=25*cluster;swap(rank[j+ui(shift,0,4)],rank[j+ui(shift,5,24)]);
        }
        int p=!batch&&h>=8&&h<16?20:80;
        for(int w=0;w<12;w++){
            int index=(h+2)*12+w;
            int pieces=batch?1:10;
            int size=external?int(round(14*(h<0?1:curve[h]))):20;
            if(env=="g_burst")size=w==0?74:11;
            if(env=="g_dense")size=w<6?43:6;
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
                run.feed(jobs,jobs.front().at,2*SECOND/pieces,h>=0);
            }
        }
    }
    run.finish();
}
// Counterexample and its matched control. The controller observes the same
// prefix in both worlds. Two urgent jobs then arrive either there or at an idle station.
void dilemma(int seed,const string& dir,bool conflict){
    RNG rng(379769+seed);
    Net n;n.B=true;n.nodes=10;n.mbps=10;n.mhz.fill(4000);n.prop.fill(10000);
    Replay run(seed,dir,conflict?"g_conflict":"g_clear",n,arms());
    constexpr i64 gap=40000;
    auto task=[](i64 t,int d,int key,int mc,int slack){
        Job x{};x.app=d%5;x.at=t;x.dst=d;x.n=1;x.mc=mc;x.due=t+slack;
        x.b[0]={key,mc,200,0,false};
        return x;
    };
    for(int i=0;i<120;i++){
        i64 t=i*2*SECOND;
        int first=ui(rng,0,9),second=(first+ui(rng,1,9))%10;
        // Padding jobs, included in all scored counts, give every arm enough
        // cumulative budget for exactly one copy on each subsequent challenge.
        Jobs pad;
        for(int v=0;v<3;v++)pad.push_back(task(t,v,-1,400,110000));
        run.feed(pad,t,gap,true);
        t+=SECOND;
        Jobs q{task(t,first,i,400,110000),task(t,second,i,400,110000)};
        run.feed(q,t,gap,true);
        t+=gap;
        int v=second;
        if(!conflict){
            v=(second+1)%10;
            if(v==first)v=(v+1)%10;
            assert(v!=first && v!=second);
        }
        Jobs next{task(t,v,-1,100,60000),task(t,v,-1,100,60000)};
        run.feed(next,t,gap,true);
    }
    run.finish();
    for(size_t i=0;i<run.logs.size();i++){
        const string &name=run.online[i].config.label;
        bool allowed=(name=="open"||name=="old");
        assert(run.logs[i].c.on==(allowed?(conflict?600:840):720));
    }
}
}
int main(int argc,char**argv){
    if(argc!=3)return 2;
    int seed=stoi(argv[1]);string dir=argv[2];
    if(seed>=7200&&seed<7500){
        assert(seed%100<30);
        g5::run_input(seed,dir,seed<7300?"g_x":seed<7400?"g_y":"g_z",true);
    }else{
        for(string env:{"g_stream","g_batch","g_burst","g_dense"})g5::run_input(seed,dir,env);
        g5::dilemma(seed,dir,true);
        g5::dilemma(seed,dir,false);
    }
}
