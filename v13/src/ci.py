"""CI projection: keep dependency release, real occupied times and cache/link simulator."""
from pathlib import Path
import subprocess,hashlib,sys,json
p=Path(sys.argv[1])
if 'v6' in str(p):
    assert hashlib.sha256(p.read_bytes()).hexdigest()==json.loads(Path('../v6/results/fire_observed.json').read_text())['trace_sha256']
s=Path('../v6/src/fire.cpp').read_text()
s=s.replace('vector<Dual> cache;', 'vector<Dual> cache; map<int,pair<Ms,Ms>> history;')
s=s.replace('cache.emplace_back(slots,mode)','cache.emplace_back(slots,"dual")')
s=s.replace('end[i]=now;', 'end[i]=now;auto& obs=history[q[i].objects.size()];obs.first+=q[i].elapsed;obs.second++;')
s=s.replace('while(!ready.empty()&&place(ready.begin()->second))ready.erase(ready.begin());',r'''
while(!ready.empty()&&find(occupied.begin(),occupied.end(),false)!=occupied.end()){
    vector<int> window; map<int,Ms> w;
    for(auto x:ready){
        int i=x.second;window.push_back(i);
        auto r=history[q[i].objects.size()];
        w[i]=(r.first+1200000)/(r.second+1);
        if(window.size()==16)break;
    }
    vector<int> orders={1};
    if(mode=="swift")orders={1,3,0,2,4};
    if(mode=="shared")orders={0,1,2,3};
    if(mode=="heft")orders={5};
    if(mode=="zhu")orders={2};
    int pick=-1,best=-1;Ms lag=0;
    for(int k:orders){
        auto order=window;
        auto score=[&](int i)->Ms{
            if(!k)return q[i].at;
            if(k==1)return q[i].due;
            if(k==2)return w[i];
            if(k==3)return q[i].due-w[i];
            if(k==4)return w[i]+4000*q[i].objects.size();
            return -w[i];
        };
        stable_sort(order.begin(),order.end(),[&](int a,int b){return score(a)<score(b);});
        Ms t=now,sum=0;int ok=0;
        for(int i:order){t+=w[i];sum+=t-now;ok+=t<=q[i].due;}
        if(ok>best||(ok==best&&sum<lag)){best=ok;lag=sum;pick=order.front();}
        if(mode=="swift"&&best==int(window.size()))break;
    }
    assert(pick>=0&&place(pick));ready.erase({q[pick].due,pick});
}''')
s=s.replace('int main(){','int main(int argc,char** argv){').replace('"checks/fire.txt"','argv[1]').replace('{"off","lru","fast","slow_fifo","slow","dual_fifo","dual","fixed","rank_fifo","rank"}','{"swift","shared","heft","edf","zhu"}')
Path("bin/ci.cpp").write_text(s)
subprocess.run('g++ -O3 -std=c++17 -I../v6/src bin/ci.cpp -o bin/ci'.split(),check=True)
subprocess.run(['bin/ci',str(p)],check=True)
