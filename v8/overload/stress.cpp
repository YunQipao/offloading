#include "common.hpp"
#include "engine8.hpp"
#include "choice8.hpp"
#include "experiment.hpp"
#ifdef NDEBUG
#error Keep assertions on
#endif
constexpr i64 horizon=END-WARM;
static_assert(WARM==48*SECOND&&END==624*SECOND);
struct Queue {
    i64 first=0,last=0,peak=0,tail=0;
    void add(i64 t,i64 z){
        i64 debt=max(z-t,0LL);
        if(t<WARM)return;
        if(t==END){tail=debt;return;}
        if(t<WARM+2*SPAN)first+=debt;
        if(t>=END-2*SPAN)last+=debt;
        peak=max(peak,debt);
    }
    void save(ostream& f,i64 step)const{
        double denom=1000.*(2*SPAN/step);
        f<<','<<first/denom<<','<<last/denom<<','<<peak/1e3<<','<<tail/1e3;
    }
};
struct Site{
    i64 n=0,cert=0,on=0,byend=0;
    Queue cpu,link;
};
void run(Experiment& x,string name,bool reject){
    Online<N8> w(x.net,make8(name));
    seven::Choice choice{name,"dual"};
    seven::Engine e(w,choice,x.cap);
    e.step_hint=x.step;e.reject=reject;e.blocked.resize(x.requests,2);
    vector<i64> finish(x.requests,-1);
    i64 mc=0,queries=0,cancelled_mc=0;
    auto emit=[&](const Jobs&q,const Result&r,const Monitor&a,const vector<size_t>&ids){
        assert(r.score.look==25*a.queries);
        queries+=a.queries;
        mc+=r.score.base+r.score.extra+r.score.look;
        for(size_t i=0;i<q.size();i++){
            assert(finish.at(ids[i])<0&&r.finish[i]>=q[i].at);
            finish[ids[i]]=r.finish[i];
        }
    };
    i64 t=0;
    size_t cursor=0;
    array<Site,N8> sites{};
    auto sample=[&]{
        for(int d=0;d<N8;d++){
            sites[d].cpu.add(t,w.st.cpu[d]);
            sites[d].link.add(t,e.lane(d));
        }
    };
    for(const auto&q:x.groups){
        e.advance(t,x.step,emit);sample();
        if(!q.empty()){
            e.submit(q,t,true,cursor);cursor+=q.size();
            e.advance(t+40000,x.step,emit);
        }
        t+=x.step;
    }
    assert(t==END&&cursor==finish.size());
    e.advance(END,x.step,emit);sample();
    e.advance(1LL<<55,x.step,emit);
    auto&s=w.st;
    assert(e.waiting.empty()&&e.done.empty());
    assert(mc+25*e.paid_rejected==accumulate(s.billed_mc.begin(),s.billed_mc.end(),0LL));
    cursor=0;
    for(auto&q:x.groups)for(auto&j:q){
        auto& z=sites[j.dst];
        bool cert=e.blocked[cursor],lost=reject&&cert;
        assert(e.blocked[cursor]<=1);
        if(lost){assert(finish[cursor]<0);cancelled_mc+=j.mc;}
        else{
            assert(finish[cursor]>=j.at);
            if(cert)assert(finish[cursor]>j.due); // shadow test on every kept job
        }
        if(j.at>=WARM){
            z.n++;z.cert+=cert;
            if(!lost&&finish[cursor]<=j.due){z.on++;z.byend+=finish[cursor]<=END;}
        }
        cursor++;
    }
    assert(s.budget+cancelled_mc==x.ind&&s.used*5<=s.budget);
    for(int d=0;d<N8;d++){
        auto&z=sites[d];auto&p=e.channel[d];
        assert(p.bytes==p.issued&&p.bytes==p.delivered);
        assert(p.pending.empty()&&p.installing.empty()&&p.work+s.busy_us[d]<=e.lane(d));
        assert(s.core_busy[d]<=horizon&&s.link_busy[d]+p.link_busy<=horizon);
        cout<<x.seed<<','<<x.net.mbps<<','<<x.loadPct<<','<<x.cpuRate<<','<<x.hash<<','<<name<<','<<reject
            <<','<<d<<','<<z.n<<','<<z.cert<<','<<z.on<<','<<z.byend
            <<','<<s.core_busy[d]<<','<<s.link_busy[d]<<','<<p.link_busy;
        z.cpu.save(cout,x.step);z.link.save(cout,x.step);
        cout<<','<<queries<<','<<e.paid_rejected<<','<<s.used<<','<<s.budget<<','<<s.all_tx<<'\n';
    }
}
void tests(){
    Net n;n.B=n.shared=true;n.nodes=N8;n.mbps=8;n.mhz[0]=1000;n.prop[0]=2000;
    Job j{};j.n=2;j.due=12000;
    j.b[0]={15,12,11};j.b[1]={22,13,10};
    State<N8>s;
    assert(!gate::impossible(j,0,n,s));
    j.due--;assert(gate::impossible(j,0,n,s));j.due++;
    s.cpu[0]=s.wire[0][0]=50000;
    assert(gate::impossible(j,0,n,s));
    j.b[0].cached=1;
    assert(gate::impossible(j,0,n,s));
    s.get(22,true)->root.end=20000;
    assert(!gate::impossible(j,0,n,s));
    assert(gate::impossible(j,12001,n,s));
    assert(window_busy(WARM-10,WARM+15)==15&&window_busy(END-3,END+5)==3);
    RNG rng(17891);
    for(int nt=0;nt<3000;nt++){
        gate::Work x; int n=ui(rng,1,10),a=ui(rng,0,45),b=ui(rng,0,45);
        for(int i=0;i<n;i++)x.add(ui(rng,1,15),ui(rng,1,15));
        bool ok=false;
        for(int m=0;m<(1<<n);m++){
            int c=0,w=0;
            for(int i=0;i<n;i++)if(m&(1<<i))c+=x.cpu[i];else w+=x.wire[i];
            ok|=c<=a&&w<=b;
        }
        assert(ok==x.fits(a,b));
    }
}
int main(int argc,char**argv){
    if(argc==1){tests();cout<<"PASS\n";return 0;}
    assert(argc==5);
    Experiment x(stoi(argv[1]),stoi(argv[2]),3600,"stream","",stoi(argv[4]),-1,stoi(argv[3]),0,5,0,0);
    cout<<setprecision(12);
    for(string a:{"eco","greedy","none"})for(bool b:{false,true})run(x,a,b);
}
