"""Build the simulation extensions from the controller shared with the live test."""
from pathlib import Path
from subprocess import run
import os
p=Path('bin')
p.mkdir(exist_ok=True)
s=Path('src/policy.hpp').read_text()
def replace(x,y):
    global s
    assert s.count(x)==1,x
    s=s.replace(x,y)
# The port-aware rescue can retry *one job*, keeping earlier jobs fixed.
replace('auto snap=a;auto used=s.used;', '''bool retry=opt==4||opt==5;
            int stages=retry&&gate?4:1;
            for(int stage=0;stage<stages;stage++){
            int style=retry?(stage==0?(opt==5?1:0):stage==1?4:stage==2?2:(opt==5?0:1)):opt;
            auto snap=a;auto used=s.used;''')
replace('if(!raw)std::stable_sort','if(!raw||stage)std::stable_sort')
replace('if(opt==1)return Time','if(style==1||style==4)return Time')
replace('if(opt==2&&freq.at(x.key)', 'if(style==2&&freq.at(x.key)')
replace('auto x=route(s,i,k,opt,','auto x=route(s,i,k,style,')
replace('bool local=!(b.mask', '''// Stop filling the local CPU when the next block would tip the
                // balance between the predicted local load and returned bytes.
                bool local=!(b.mask''')
replace('for(int k:ids){','''Time incoming=0;
            Time initial=localBudget;
            Time room=max(0LL,j.due-now-s.res[3*d+1].busy(now,j.due));
            if(style==4)for(auto k:ids)if(!(j.blocks[k].mask&(1u<<d)))incoming+=cfg.wire(j.blocks[k].out_bytes);
            for(int k:ids){''')
replace('auto x=route(s,i,k,style,','''if(style==4 && !(b.mask&(1u<<d))){
                    incoming-=cfg.wire(b.out_bytes);
                    local=local&&(localBudget-cfg.work(b,d)>=room-incoming||incoming>=room);
                }
                auto x=route(s,i,k,style,''')
replace('Time initial=localBudget;','')
replace('if(opt==1 && preferLocal && v==d)x.value=now-1;','''if(opt==1 && preferLocal && v==d)x.value=now-1;
                if(opt==4){
                    // A paired route may be preferred to an earlier local finish.
                    // Every interval is still checked exactly.
                    if(preferLocal&&v==d)x.value=now-1;
                    if(!preferLocal&&v!=d)x.value=now+(x.end-now)/8;
                }''')
replace('p.actions.push_back({i,k,v,','''if(style==4&&v!=d)room-=cfg.wire(b.out_bytes);
                p.actions.push_back({i,k,v,''')
replace('a=snap;s.used=used;p.rejected.push_back(i);p.failConflict++;',
        '''a=snap;s.used=used;
                if(stage+1<stages){p.trials++;continue;}
                p.rejected.push_back(i);p.failConflict++;''')
replace('p.finish[i]=end;a.elapsed+=end-now;','''p.finish[i]=end;a.elapsed+=end-now;
            }
            break;''')
replace('Plan best=once(0,0);','''if(mode=="fit"||mode=="fit2"){
            Plan p=once(4,4);
            if(mode=="fit2"&&p.good<n){
                auto q=once(1,5);if(rank(q)<rank(p))p=std::move(q);
            }
            p.trials=calls;return p;
        }
        Plan best=once(0,0);''')
replace('bool urgent=best.good<n;', '''if((mode=="repair"||mode=="joint")&&best.good<n){
            keep(once(4,4));keep(once(1,5));branches=1;
        }
        bool urgent=best.good<n;''')
replace('mode=="adaptive"||mode=="switch"', 'mode=="adaptive"||mode=="joint"||mode=="switch"')
replace('mode=="adaptive"&&best.good<n','(mode=="adaptive"||mode=="joint")&&best.good<n')
replace('++calls;keep(run(o,3));','++calls;keep(run(o,mode=="joint"?4:3));')
(p/'policy.hpp').write_text(s)
for name in ['bench','check']:
    src=Path('src' if name=='bench' else 'tests',name+'.cpp')
    (p/src.name).write_text(src.read_text())
    run([os.getenv('CXX','g++'),'-O3','-std=c++17','-Wall','-Ibin','-Isrc',str(p/src.name),'-o','bin/'+name],check=True)
run(['bin/check'],check=True)
