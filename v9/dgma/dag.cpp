// Out-of-domain diagnostic for Chen et al., Sections III and VI.
// Capacity allocation is learned separately with the placement actor frozen.
#include "dgma8.hpp"
#include <memory>
#include <iomanip>
using namespace dgma;
namespace stress {
constexpr int U=100,S=9,L=10,T=L+2,F=7;
using Weight=array<double,F>;
double dotw(const Weight& a,const Weight& b){
    return inner_product(a.begin(),a.end(),b.begin(),0.);
}
enum class Rule { learned, equal, local, nearest };
struct RNG9 {
    mt19937_64 g;
    explicit RNG9(int seed):g(seed){}
    double real(){return (g()>>11)*0x1.0p-53;}
    int integer(int lo,int hi){return lo+int(g()%(hi-lo+1));}
};
struct Job9 {
    double cpu=0,deadline=0,total=0,local=0;
    double mc[T]{},data[T]{},priority[T]{};
    double edge[T][T]{}; // Mbit per edge. Virtual arcs are tagged with -1.
    double rate[S+1]{},gain[S+1]{};
    int loc[T]{},agent=0,edges=0,depth=0,coverage=0;
    float out[A]{};
    void graph(RNG9& r){
        depth=r.integer(3,7);
        int count=min(23,int(round(45.*r.integer(1,5)/10)));
        double ccr=r.integer(1,5)*.1;
        vector<vector<int>> layers(depth);
        int assigned[L+1]{};
        for(int k=1;k<=L;k++){
            mc[k]=r.integer(200,600);total+=mc[k];
            data[k]=r.integer(140,260)*.008; // Mbit
            int level=(k-1)*depth/L;
            layers[level].push_back(k);
            assigned[k]=level;
        }
        auto add=[&](int i,int j){
            assert(i<j);
            if(!edge[i][j]){edge[i][j]=.5+r.real();edges++;}
        };
        for(int i=0;i<depth-1;i++){
            auto &p=layers[i],&q=layers[i+1];
            for(size_t h=0;h<max(p.size(),q.size());h++)add(p[h%p.size()],q[h%q.size()]);
        }
        vector<pair<int,int>> remaining;
        for(int i=1;i<=L;i++)for(int j=i+1;j<=L;j++)
            if(assigned[i]<assigned[j]&&!edge[i][j])remaining.emplace_back(i,j);
        shuffle(remaining.begin(),remaining.end(),r.g);
        for(auto [i,j]:remaining)if(edges<count)add(i,j);
        for(int j:layers.front())edge[0][j]=-1.;
        for(int i:layers.back())edge[i][L+1]=-1.;
        double volume=0;
        int fanin[T]{};
        for(int i=0;i<T;i++)for(int j=i+1;j<T;j++)if(edge[i][j]){
            fanin[j]++;
            volume+=max(0.,edge[i][j]);
        }
        double central[T]{},peak=0,largest=0;
        for(int i=1;i<=L;i++){
            assert(fanin[i]>0);
            for(int j=i+1;j<T;j++)if(edge[i][j]){
                central[i]+=1./fanin[j];
                if(edge[i][j]>0)edge[i][j]*=ccr*total/volume;
            }
            assert(central[i]>0);
            peak=max(peak,central[i]);
            largest=max(largest,mc[i]);
        }
        for(int i=1;i<=L;i++)priority[i]=(central[i]/peak+1.+mc[i]/largest)/3.;
        local=total/cpu;
        deadline=local*(1.1+.4*r.integer(0,2));
    }
    void actor(const Network& net){
        // Reverse topological message passing on all real arcs and both virtual nodes.
        auto& g=net.graph;
        dgma::State h[T]{};
        float states[3*H],x[D+H]{};
        for(int i=0;i<T;i++)for(int j=0;j<H;j++){
            h[i][j]=tanh(g.bias[j]+g.initial[j][0]*mc[i]/600+g.initial[j][1]*data[i]/2.08+
                         g.priority[j]*priority[i]);
        }
        copy_n(h[0].data(),H,states);
        for(int l=0;l<2;l++){
            for(int i=T-1;i>=0;i--){
                double score[T]{},mx=-1e100,sum=0;
                for(int j=i+1;j<T;j++)if(edge[i][j]){
                    double amount=i==0?data[j]:max(0.,edge[i][j]);
                    score[j]=dgma::dot(g.att[l],h[i].data(),H)+dgma::dot(g.att[l]+H,h[j].data(),H)
                               +g.att[l][2*H]*min(3.,amount/2.08);
                    mx=max(mx,score[j]);
                }
                dgma::State v{};
                for(int j=i+1;j<T;j++)if(edge[i][j])sum+=(score[j]=exp(score[j]-mx));
                for(int j=i+1;j<T;j++)if(edge[i][j])
                    for(int p=0;p<H;p++)v[p]+=score[j]/sum*h[j][p];
                h[i]=g.cell[l](v,h[i]);
            }
            copy_n(h[0].data(),H,states+(l+1)*H);
        }
        for(int i=0;i<H;i++)x[D+i]=g.offset[i]+dgma::dot(states,g.readout[i],3*H);
        for(int k=1;k<=L;k++){x[k-1]=mc[k]/600;x[k+9]=data[k]/2.08;x[k+19]=priority[k];}
        x[30]=cpu/8000;x[50]=400./cpu;
        for(int j=1;j<=S;j++){
            x[30+j]=rate[j]?1:0; // clipped to maximum representable normalized capacity
            x[50+j]=rate[j]?min(3.,400./30000+1.6/rate[j]):3.;
            x[60+j]=rate[j]?min(3.,1.6/rate[j]):3.;
        }
        x[70]=min(3.,deadline);x[71]=local;x[72]=agent?min(3.,10/rate[agent]):3.;
        x[73]=x[74]=1.;
        float a[512],b[256];
        int row=agent?agent-1:9;
        net.l1.forward(row,x,a);net.l2.forward(row,a,b);net.l3.forward(row,b,out);
        for(int k=1;k<=L;k++){
            int v=0;
            for(int j=1;j<=S;j++)if(rate[j]&&out[(k-1)*N+j]>out[(k-1)*N+v])v=j;
            loc[k]=v;
            assert(!v||rate[v]>0);
        }
    }
};
struct Frame {
    Job9 user[U];
    int changes=0;
};
using Sample=vector<Frame>;
Sample generate(int seed,int slots){
    RNG9 r(seed);
    normal_distribution<double> gaussian;
    double pos[U][2],speed[U][2],hz[U];
    int previous[U]{};
    for(int i=0;i<U;i++){
        hz[i]=2000+1000*r.real();
        for(int d=0;d<2;d++){pos[i][d]=800*r.real();speed[i][d]=15*gaussian(r.g);}
    }
    Sample sample(slots);
    for(int t=0;t<slots;t++){
        auto& f=sample[t];
        for(int i=0;i<U;i++){
            auto& q=f.user[i];q.cpu=hz[i];
            for(int d=0;d<2;d++){
                auto& v=speed[i][d];auto& x=pos[i][d];
                v=.8*v+9.*gaussian(r.g);x+=v;
                if(x<0||x>800){x=x<0?-x:1600-x;v=-v;}
                assert(x>=0&&x<=800);
            }
            for(int j=1;j<=S;j++){
                double x=((j-1)%3+.5)*800./3,y=((j-1)/3+.5)*800./3;
                double dist=hypot(x-pos[i][0],y-pos[i][1]);
                if(dist>200)continue;
                q.gain[j]=1e-3/pow(max(dist,1.),2.8);
                if(q.gain[j]>q.gain[q.agent])q.agent=j;
                q.coverage++;
            }
            f.changes+=t&&previous[i]!=q.agent;previous[i]=q.agent;
            q.graph(r);
        }
        for(auto& q:f.user)for(int j=1;j<=S;j++)if(q.gain[j]){
            // Pilots from covered TDs. Fixed user set for identical physical rates across arms.
            double den=1e-14;
            for(auto& other:f.user)if(other.gain[j]<q.gain[j])den+=2*other.gain[j];
            q.rate[j]=20*log2(1+2*q.gain[j]/den);
        }
    }
    return sample;
}
void assign(Sample& sample,const Network& net){
    for(auto& f:sample)for(auto& q:f.user)q.actor(net);
}
struct Stat {
    double utility=0,on=0,lat=0,energy=0,edge=0,coverage=0,handoffs=0,dependencies=0,depth=0;
    Weight gradient{};
    int n=0;
    void add(const Stat& v){
        utility+=v.utility;on+=v.on;lat+=v.lat;energy+=v.energy;edge+=v.edge;coverage+=v.coverage;
        handoffs+=v.handoffs;dependencies+=v.dependencies;depth+=v.depth;n+=v.n;
        for(int k=0;k<F;k++)gradient[k]+=v.gradient[k];
    }
};
Stat evaluate(const Frame& f,double hz,const Weight& w,Rule mode,bool gradient){
    struct Allocation{int site;double score,work=0,share=0;Weight feat;};
    Allocation a[U][T]{};
    double sums[S+1]{},used[S+1]{};
    Stat v;v.n=U;v.handoffs=f.changes;
    for(int i=0;i<U;i++)for(int k=1;k<=L;k++){
        auto& q=f.user[i];
        int j=mode==Rule::local?0:mode==Rule::nearest?q.agent:q.loc[k];
        assert(j==0||q.rate[j]>0);
        auto& p=a[i][k];p.site=j;
        if(!j)continue;
        v.edge++;
        p.feat={q.out[99+k],q.mc[k]/600.,q.priority[k],k*.1,1./q.local,
                q.data[k]/2.08,1./(q.rate[j]+1.)};
        p.score=mode==Rule::learned?exp(dotw(w,p.feat)):1.;
        sums[j]+=p.score;
    }
    double mass[S+1]{};
    for(int i=0;i<U;i++){
        auto& q=f.user[i];
        double clock=0,finish[T]{},energy=0;
        int pred[T]{},last=0;
        for(int k=1;k<=L+1;k++){
            auto& node=a[i][k];int j=node.site;
            double ready=0;
            if(j){
                ready=q.data[k]/q.rate[j];
                energy+=2*ready;
            }
            for(int p=1;p<k;p++)if(q.edge[p][k]){
                int src=a[i][p].site;
                double t=finish[p];
                if(j!=src&&q.edge[p][k]>0){
                    double mb=q.edge[p][k];
                    if(!src){t+=mb/q.rate[j];energy+=2*mb/q.rate[j];}
                    else if(!j)t+=mb/q.rate[src];
                    else t+=mb*(abs((src-1)%3-(j-1)%3)+abs((src-1)/3-(j-1)/3))/10000.;
                }
                if(t>ready){ready=t;pred[k]=p;}
            }
            if(j){
                node.share=node.score/sums[j];
                node.work=q.mc[k]/(node.share*hz);
                used[j]+=node.share;
                finish[k]=ready+node.work;
            }else if(k<=L){
                if(clock>ready){pred[k]=last;ready=clock;}
                finish[k]=clock=ready+q.mc[k]/q.cpu;last=k;
                energy+=.1*pow(q.cpu*.001,3.)*q.mc[k]/q.cpu;
            }else finish[k]=ready;
            if(k<=L)for(int p=1;p<k;p++)if(q.edge[p][k])assert(finish[k]>=finish[p]);
        }
        double elocal=.1*pow(q.cpu*.001,3.)*q.local;
        double delay=finish[L+1];
        v.utility+=1.-.5*(delay/q.local+energy/elocal);
        v.on+=delay<=q.deadline;v.lat+=delay;v.energy+=energy;
        v.coverage+=q.coverage>1;v.dependencies+=q.edges;v.depth+=q.depth;
        if(gradient)for(int k=pred[L+1];k>0;k=pred[k]){
            auto& p=a[i][k];
            if(!p.site)continue;
            double g=.5*p.work/q.local;
            mass[p.site]+=g;
            for(int h=0;h<F;h++)v.gradient[h]+=g*p.feat[h];
        }
    }
    for(int j=1;j<=S;j++)assert(abs(used[j]-(sums[j]>0?1.:0.))<1e-8);
    if(gradient)for(auto& row:a)for(auto& p:row)if(p.site)
        for(int h=0;h<F;h++)v.gradient[h]-=mass[p.site]*p.share*p.feat[h];
    return v;
}
Stat metric(const Sample& s,double hz,Weight w,Rule mode){
    Stat o;
    for(auto& f:s)o.add(evaluate(f,hz,w,mode,false));
    return o;
}
void tests(const Frame& f){
    auto q=evaluate(f,30000,{},Rule::local,false);
    assert(q.on==U&&abs(q.utility)<1e-8);
    Weight w{.82,.15,-.2,.1,.3,.18,.01};
    auto x=evaluate(f,30000,w,Rule::learned,true);
    for(int k=0;k<F;k++){
        auto a=w,b=w;a[k]+=1e-5;b[k]-=1e-5;
        double g=(evaluate(f,30000,a,Rule::learned,false).utility-
                  evaluate(f,30000,b,Rule::learned,false).utility)/2e-5;
        assert(abs(g-x.gradient[k])<1e-3*max(1.,abs(g)));
    }
    assert(x.edge>0&&x.edge<U*L);
    cout<<"DAG validity, local reference, CPU conservation and seven derivatives passed\n";
}
Weight fit(const Network& net){
    auto train=generate(73000,30),valid=generate(73001,8);
    assign(train,net);assign(valid,net);
    tests(train[0]);
    ofstream log("results/dag_training.csv");log<<setprecision(12);
    log<<"seed,step,train_utility,validation_utility";
    for(int h=0;h<F;h++)log<<",w"<<h;
    log<<"\n";
    Weight best{};double score=-1e100;
    for(int seed=73002;seed<=73004;seed++){
        RNG9 r(seed);
        Weight w{1.},m{},v{};
        for(int t=0;t<=300;t++){
            if(t){
                auto a=evaluate(train[r.integer(0,29)],30000,w,Rule::learned,true);
                for(int j=0;j<F;j++){
                    double g=a.gradient[j]/U;
                    m[j]=.9*m[j]+.1*g;v[j]=.999*v[j]+.001*g*g;
                    w[j]+=.03*(m[j]/(1-pow(.9,t)))/(sqrt(v[j]/(1-pow(.999,t)))+1e-8);
                }
            }
            if(t%10==0){
                double val=metric(valid,30000,w,Rule::learned).utility/(8*U);
                log<<seed<<","<<t<<","<<metric(train,30000,w,Rule::learned).utility/(30*U)<<","<<val;
                for(auto x:w)log<<","<<x;
                log<<"\n";
                if(val>score){score=val;best=w;}
            }
        }
    }
    return best;
}
int run(){
    auto v9=make_unique<Network>("models/actor.bin");
    auto v8=make_unique<Network>("../../v8/src/dgma/actor.bin");
    auto init=make_unique<Network>("models/initial.bin");
    Weight fitted=fit(*v9);
    ofstream out("results/dag_test.csv");out<<setprecision(12);
    out<<"seed,ghz,policy,tasks,utility,on_pct,delay_s,energy_J,edge_pct,multi_pct,handoffs,arcs,depth\n";
    for(int seed=73100;seed<73120;seed++){
        auto test=generate(seed,8);
        auto record=[&](string name,Weight w,Rule mode){
            for(double hz:{30000.,80000.}){
                auto s=metric(test,hz,w,mode);
                double n=s.n;
                out<<seed<<","<<hz/1000<<","<<name<<","<<n<<","<<s.utility/n<<","<<100*s.on/n
                   <<","<<s.lat/n<<","<<s.energy/n<<","<<100*s.edge/n/L<<","<<100*s.coverage/n
                   <<","<<s.handoffs<<","<<s.dependencies/n<<","<<s.depth/n<<"\n";
            }
        };
        record("local",{},Rule::local);record("nearest",{},Rule::nearest);
        assign(test,*init);record("initial",{1.},Rule::learned);
        assign(test,*v8);record("v8",{1.},Rule::learned);
        assign(test,*v9);record("v9",{1.},Rule::learned);
        record("equal",{},Rule::equal);record("fit",fitted,Rule::learned);
    }
    assert(out);
    return 0;
}
}
int main(){return stress::run();}
