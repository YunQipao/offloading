#include "policy.hpp"
#include "machine.hpp"
namespace live9 {
constexpr int J=8,H=4;
struct Batch {
    vector<top9::Job> jobs;
    Ref query[J][H],answer[J][H];
    T at=0,issued=-1,planned=-1,ns_plan=0;
    int replied=0,tries=0;
    int hits=0,local=0,joins=0,copies=0,opened=0,up=0,down=0;
    bool reject[J]{},recorded[J][H]{};
    T done[J]{};
};
struct Entry{Ref data;T expiration=0,use=0;};
struct Cache {
    Entry obj[K];Ref fills[K];
    int seen[K]{},freq[K]{},used=0,left=limit;
    T peak=0,fast=0,slow=0,charged=0,evicted=0;
    void expire(T now){
        for(auto& x:obj)if(x.data&&x.expiration<=now){
            used-=x.data->z.size();x.data.reset();
        }
        assert(used>=0&&used<=limit);
    }
    void install(int k,Ref z,T t,bool bg){
        assert(z&&z->ready>=0&&z->z==expected[k]);
        if(obj[k].data){obj[k].use=t;return;}
        int n=z->z.size();
        if(!bg){
            if(left<n||fills[k])return;
            left-=n;charged+=n;
        }
        while(used+n>limit){
            Entry* least=nullptr;
            for(auto& x:obj)if(x.data&&(!least||x.use<least->use))least=&x;
            assert(least);used-=least->data->z.size();least->data.reset();evicted++;
        }
        used+=n;peak=max(peak,T(used));(bg?slow:fast)+=n;
        obj[k]={z,t+ttl,t};
        assert(used<=limit&&left>=0);
    }
};
vector<Batch> trace(int seed,int slots,int interval){
    RNG g(714123+seed);
    vector<Batch> frames(slots);
    vector<int> station(N),keys(K);
    iota(station.begin(),station.end(),0);iota(keys.begin(),keys.end(),0);
    shuffle(station.begin(),station.end(),g);shuffle(keys.begin(),keys.end(),g);
    for(int i=0;i<slots;i++){
        auto& b=frames[i];b.at=T(i)*interval;
        vector<int> receivers;
        for(int j=0;j<J;j++)receivers.push_back(station[(j%6+i/3)%N]);
        shuffle(receivers.begin(),receivers.end(),g);
        for(int j=0;j<J;j++){
            top9::Job job{};job.dst=receivers[j];T base=0;
            set<int> present;
            for(int l=0;l<H;l++){
                int k;
                do{
                    int r=draw(g,0,99);
                    int ix=r<78?(i<slots/2?0:10)+draw(g,0,15):draw(g,0,K-1);
                    k=keys[ix];
                }while(!present.insert(k).second);
                job.blocks.push_back({k,cost[k],B,int(expected[k].size()),0});base+=cost[k];
            }
            job.due=b.at+base*(17+4*draw(g,0,2))/10;
            b.jobs.push_back(std::move(job));
        }
    }
    return frames;
}
struct Run : Machine{
    vector<Batch> f;
    array<Cache,N> store;
    const string arm;
    bool gate;
    T horizon;
    T frames=1,refresh_ns=0,dir_ns=0,write_ns=0,drain=0;
    T delivered=0,checked=0,scheduled=0,last_job=0;
    Run(const vector<Batch>& basis,int rate,string arm,bool enabled,int step):
        Machine(rate),f(basis),arm(arm),gate(enabled),horizon(T(step)*f.size()){}
    void refresh(){
        T a=ns();frames++;
        for(int d=0;d<N;d++){
            auto &c=store[d];c.left=limit;
            vector<int> ord;
            for(int k=0;k<K;k++)if(c.freq[k]&&!c.obj[k].data&&!c.fills[k])ord.push_back(k);
            stable_sort(ord.begin(),ord.end(),[&](int i,int j){
                return c.freq[i]*expected[j].size()>c.freq[j]*expected[i].size();
            });
            for(int k:ord){
                int n=expected[k].size();if(n>c.left)continue;
                for(int v=0;v<N;v++)if(v!=d&&store[v].obj[k].data){
                    c.fills[k]=add(FILL,k,v,d,store[v].obj[k].data);
                    c.left-=n;c.charged+=n;scheduled+=n;break;
                }
            }
            fill(c.freq,c.freq+K,0);
        }
        refresh_ns+=ns()-a;
    }
    void signal(Batch& b){
        b.issued=now();assert(b.issued>=b.at);
        for(int j=0;j<J;j++)for(int m=0;m<H;m++){
            auto& x=b.jobs[j];auto k=x.blocks[m].key,d=x.dst;
            b.query[j][m]=add(ASK,k,d,d,input[k]);store[d].freq[k]++;
        }
    }
    bool ready(Batch& b,T t)const{
        if(t>=b.at+wait_us)return true;
        for(auto& row:b.query)for(auto&q:row)if(q->ready<0)return false;
        return true;
    }
    void dispatch(Batch& b){
        // A paid version may only expose a directory entry after its reply.
        auto a=ns();T start=now();
        for(auto& c:store)c.expire(start);
        for(int j=0;j<J;j++)for(int m=0;m<H;m++){
            auto& x=b.jobs[j].blocks[m];auto q=b.query[j][m];
            if(q->ready>=0&&q->ready<=b.at+wait_us){
                for(int v=0;v<N;v++)if(store[v].obj[x.key].data)x.mask|=1u<<v;
                b.replied++;
            }
        }
        dir_ns+=ns()-a;
        a=ns();
        T t=now();auto sites=quote(t);
        auto p=top9::choose(b.jobs,sites,rate,t,arm,gate);
        b.ns_plan=ns()-a;b.planned=now();b.tries=p.trials;
        assert(b.tries>=1&&b.tries<=10);
        for(int j:p.rejected){
            assert(gate&&j>=0&&j<J&&!b.reject[j]);b.reject[j]=true;
        }
        vector<Ref> providers;
        list<Op> new_ops;
        auto enqueue=[&](Kind type,int k,int u,int v,Ref src,T order){
            auto data=add(type,k,u,v,src);
            new_ops.splice(new_ops.end(),ops,prev(ops.end()));
            new_ops.back().order=order;
            return data;
        };
        T budget=0,spent=0;
        for(auto&job:b.jobs)for(auto& x:job.blocks)budget+=x.cpu;
        for(auto& action:p.actions){
            int j=action.job,m=action.block,v=action.site;
            auto& x=b.jobs.at(j);auto& block=x.blocks.at(m);
            int d=x.dst,k=block.key;
            assert(v>=0&&v<N&&!b.reject[j]&&!b.answer[j][m]);
            Ref source;
            if(action.hit){
                assert((block.mask>>v)&1);
                auto& e=store[v].obj[k];source=e.data;e.use=now();
                b.hits++;b.local+=v==d;
            }else if(action.parent>=0){
                auto& root=p.actions.at(action.parent);
                assert(root.site==v&&b.jobs.at(root.job).blocks.at(root.block).key==k);
                source=providers.at(action.parent);b.joins++;
            }else{
                Ref raw=input[k];
                if(d!=v){raw=enqueue(UPLOAD,k,d,v,raw,action.upload);b.up+=B;}
                source=enqueue(PACK,k,v,v,raw,action.start);b.opened++;
                if(action.copy){b.copies++;spent+=block.cpu;}
            }
            assert(source);providers.push_back(source);
            if(v==d)b.answer[j][m]=source;
            else{
                b.answer[j][m]=enqueue(RETURN,k,v,d,source,action.download);
                b.down+=expected[k].size();
            }
        }
        assert(5*spent<=budget);
        // Preserve the actual planner's gap insertions within this release.
        // Never wait until a virtual start time. Dependencies and resource
        // serialization determine physical start and completion.
        new_ops.sort([](auto&a,auto&b){return a.order<b.order;});
        ops.splice(ops.end(),new_ops);
        for(int j=0;j<J;j++)for(int m=0;m<H;m++)assert(bool(b.answer[j][m])!=b.reject[j]);
    }
    void receive(int submitted){
        T a=ns(),t=now();
        for(auto& c:store){
            c.expire(t);
            for(int k=0;k<K;k++)if(c.fills[k]&&c.fills[k]->ready>=0){
                c.install(k,c.fills[k],t,true);c.fills[k].reset();
            }
        }
        for(int i=0;i<submitted;i++){
            auto& b=f[i];
            if(b.planned<0)continue;
            for(int j=0;j<J;j++)if(!b.reject[j]&&!b.done[j]){
                auto& x=b.jobs[j];bool full=true;
                auto& c=store[x.dst];
                for(int m=0;m<H;m++){
                    if(b.recorded[j][m])continue;
                    auto z=b.answer[j][m];if(z->ready<0){full=false;continue;}
                    int k=x.blocks[m].key;
                    assert(z->z==expected[k]);b.recorded[j][m]=true;checked++;
                    if(++c.seen[k]>=2)c.install(k,z,t,false);
                }
                if(full){
                    b.done[j]=now();assert(b.done[j]>=b.planned&&b.done[j]>=b.at);
                    last_job=max(last_job,b.done[j]);delivered++;
                }
            }
        }
        write_ns+=ns()-a;
    }
    void execute(){
        int i=0,n=f.size(),j=0;
        epoch=ns();
        T next=period;
        while(true){
            reap();receive(i);
            T t=now();assert(t<15000000);
            while(next<horizon&&next<=t){refresh();next+=period;}
            while(i<n&&f[i].at<=t)signal(f[i++]);
            while(j<i&&ready(f[j],now()))dispatch(f[j++]);
            receive(i);
            if(i==n&&j==n&&ops.empty()&&bg.empty())break;
            T wake=t+10000;
            if(next<horizon)wake=min(wake,next);
            if(i<n)wake=min(wake,f[i].at);
            if(j<i)wake=min(wake,f[j].at+wait_us);
            pump(wake);
        }
        drain=now();assert(count[ASK]==T(f.size())*J*H);
        assert(scheduled==amount[FILL]&&checked==delivered*H);
        T uploads=0,returns=0,opened=0;
        for(auto& b:f){
            opened+=b.opened;uploads+=b.up;returns+=b.down;
            for(int j=0;j<J;j++)assert(b.reject[j]?b.done[j]==0:b.done[j]>0);
        }
        assert(uploads==amount[UPLOAD]&&returns==amount[RETURN]&&opened==count[PACK]);
        for(auto& c:store){
            assert(c.peak<=limit&&c.charged<=frames*limit&&c.left>=0);
            for(auto& z:c.fills)assert(!z);
        }
    }
};
struct Output{
    ofstream jobs,trial,batch;
    explicit Output(const string& dir):jobs(dir+"/requests.csv"),trial(dir+"/trials.csv"),batch(dir+"/batches.csv"){
        assert(jobs&&trial&&batch);
        jobs<<"seed,step_us,batch,job,dst,at_us,due_us,k0,k1,k2,k3\n";
        trial<<"seed,step_us,mbps,order,arm,gate,wall_us,last_job_us,accepted,checked,pack_ns,query_ns,query_n,dir_ns,write_ns,refresh_ns,up_bytes,down_bytes,bg_bytes,bg_n,blocked,hold_us,fast_bytes,refresh_bytes,written_charged,peak_bytes,evicted,periods\n";
        batch<<"seed,step_us,mbps,arm,gate,batch,issued_us,planned_us,plan_ns,trials,query_ok,hits,local,joins,copies,opened,up_bytes,down_bytes,reject,on_time";
        for(int j=0;j<J;j++)batch<<",j"<<j;
        batch<<"\n";
    }
    void inputs(const vector<Batch>& f,int seed,int step){
        int idx=0;
        for(auto& b:f){
            int n=0;
            for(auto& x:b.jobs){
                jobs<<seed<<','<<step<<','<<idx<<','<<n++<<','<<x.dst<<','<<b.at<<','<<x.due;
                for(auto& y:x.blocks)jobs<<','<<y.key;
                jobs<<'\n';
            }
            idx++;
        }
    }
    void report(Run& r,int seed,int step,int order){
        T fast=0,slow=0,peak=0,charge=0,evicted=0;
        for(auto& c:r.store){
            fast+=c.fast;slow+=c.slow;charge+=c.charged;peak=max(peak,c.peak);evicted+=c.evicted;
        }
        assert(charge==fast+r.amount[FILL]&&slow<=r.amount[FILL]);
        trial<<seed<<','<<step<<','<<r.rate<<','<<order<<','<<r.arm<<','<<int(r.gate)<<','<<r.drain
            <<','<<r.last_job<<','<<r.delivered<<','<<r.checked<<','<<r.cpu_ns[PACK]<<','<<r.cpu_ns[ASK]<<','<<r.count[ASK]
            <<','<<r.dir_ns<<','<<r.write_ns<<','<<r.refresh_ns<<','<<r.amount[UPLOAD]<<','<<r.amount[RETURN]<<','<<r.amount[FILL]
            <<','<<r.count[FILL]<<','<<r.blocked<<','<<r.waiting_us<<','<<fast<<','<<slow<<','<<charge<<','<<peak<<','<<evicted<<','<<r.frames<<'\n';
        int idx=0;
        for(auto& b:r.f){
            int dropped=0,on=0;
            for(int j=0;j<J;j++){dropped+=b.reject[j];on+=!b.reject[j]&&b.done[j]<=b.jobs[j].due;}
            batch<<seed<<','<<step<<','<<r.rate<<','<<r.arm<<','<<int(r.gate)<<','<<idx++<<','<<b.issued
                 <<','<<b.planned<<','<<b.ns_plan<<','<<b.tries<<','<<b.replied<<','<<b.hits<<','<<b.local
                 <<','<<b.joins<<','<<b.copies<<','<<b.opened<<','<<b.up<<','<<b.down<<','<<dropped<<','<<on;
            for(auto t:b.done)batch<<','<<t;
            batch<<'\n';
        }
        trial.flush();batch.flush();jobs.flush();assert(trial&&batch&&jobs);
    }
};
}
int main(int argc,char** argv){
    using namespace live9;
    assert(argc==6);
    for(int v=0;v<N;v++)worker[v].start(v);
    pin(N);
    for(auto& s:socket_at)s.connect_local();
    int first=stoi(argv[2]),n=stoi(argv[3]),slots=stoi(argv[5]);
    string d=argv[4];
    ofstream clockfile(d+"/calibration.csv");assert(clockfile);
    calibrate(argv[1],clockfile);clockfile.close();
    Output output(d);
    RNG order(582902);
    vector<pair<int,int>> profiles{{20000,32},{20000,120},{30000,32},{30000,120}};
    vector<pair<string,bool>> menu;
    for(string a:{"direct","none","port","group","adaptive"})for(bool g:{false,true})menu.emplace_back(a,g);
    T base=ns();
    for(int seed=first;seed<first+n;seed++){
        shuffle(profiles.begin(),profiles.end(),order);
        for(auto [step,rate]:profiles){
            auto f=trace(seed,slots,step);
            if(rate==32)output.inputs(f,seed,step);
            shuffle(menu.begin(),menu.end(),order);
            int ix=0;
            for(auto [name,gate]:menu){
                Run r(f,rate,name,gate,step);
                r.execute();output.report(r,seed,step,ix++);
            }
            cerr<<seed<<" step="<<step<<" @"<<rate<<" Mbps in "<<(ns()-base)*1e-9<<" s\n";
        }
    }
    for(auto& w:worker)w.finish();
}
