"""Generate v11 from the pinned v10 implementation. Fail closed on source drift."""
from pathlib import Path
import subprocess
g=Path('../v10/src/build.py').read_text().split("subprocess.run(")[0].replace("Path('src/guard.inc')","Path('../v10/src/guard.inc')")
ns={}
exec(g,ns)
patch,d=ns['patch'],ns['d']
def src(f):return Path('src/'+f).read_text()
a=Path('../v10/src/adapters.hpp').read_text()
a=patch(a,'struct Advice {',src('features.inc')+'\nstruct Advice {')
a=patch(a,'if(he::pgd','''if(F.own){
                    // Estimate class hit rates from already observed requests
                    // and resident versions. No mask is given to a new job.
                    seen={};array<double,5> totals{};
                    for(auto h:history)totals[h.first%125/25]+=h.second;
                    for(auto h:history){
                        int cl=h.first%125/25;double p=h.second/totals[cl];bool any=false;
                        for(int v=0;v<10;v++)if(cc[v].store.count(h.first)){
                            seen.local[10*cl+v]+=p;any=true;
                        }
                        if(any)seen.any[cl]+=p;
                    }
                }
                if(he::pgd''')
(d/'adapters.hpp').write_text(a)
s=(d/'policy.hpp').read_text()
s=patch(s,'constexpr double ws=25,eta=.1','inline double ws=25;\nconstexpr double eta=.1')
s=patch(s,'auto rank=[d]', '''if((mode=="pack"||mode=="both"||mode=="safe"||mode=="hybrid")&&opt==6){
                // Intervene on placement only for new work. Keep the EDF
                // hit, merge and duplicate comparison otherwise unchanged.
                x.value=x.end;
                if(!b.mask&&!live&&v==preferred&&
                    (mode=="pack"||mode=="both"||x.end<=j.due))x.value=-1;
            }
            if(opt==6&&F.own&&F.option!="fallback"){
                // Respect the chosen owner even if an EFT route is faster.
                if(x.copy&&x.end<=j.due)x.value=-4;
                else if(x.hit)x.value=-3;
                else if(x.idx!=-1)x.value=-2;
                else if(v==preferred)x.value=-1;
            }
            auto rank=[d]''')
s=patch(s,'mode!="none"&&mode!="edf0"','F.dup&&mode!="none"&&mode!="edf0"')
s=patch(s,'&&urgent&&contested','&&urgent&&contested&&F.group')
s=patch(s,'bool zhuMode=mode=="zhu"','bool zhuMode=mode=="dynamic"||mode=="pack"||mode=="both"||mode=="safe"||mode=="hybrid"||mode=="zhu"')
s=patch(s,'for(int r=pos;r<n;r++)','for(int r=pos;r<((mode=="pack"||mode=="safe")?pos+1:n);r++)')
s=patch(s,'pref=adv.route(d,b.key%125/25);','pref=F.own?F.placement.at({i,k}):adv.route(d,b.key%125/25);')
s=patch(s,'for(int pos=0;', '''map<pair<int,int>,Time> arrived;
        for(int pos=0;''')
s=patch(s,'int pref=-1;', '''if(F.own&&!F.he&&arrived.count({b.key,d})&&arrived.at({b.key,d})<=j.due){
                    end=max(end,arrived.at({b.key,d}));a.joins++;continue;
                }
                int pref=-1;''')
s=patch(s,'if(x.hit)a.hits++;','''// Expiry is stage-local. Do not cancel a started stage or
                // release a reservation belonging to an earlier job.
                end=max(end,x.end);
                if(x.hit)a.hits++;''')
s=patch(s,'auto w=cfg.wire(b.in_bytes);','if(!gate&&x.upload>=j.due)continue;\n                        auto w=cfg.wire(b.in_bytes);')
s=patch(s,'reserve(3*v,x.start','if(!gate&&x.start>=j.due)continue;\n                    reserve(3*v,x.start')
s=patch(s,'auto&g=s.live[b.key];','if(F.share){auto&g=s.live[b.key];')
s=patch(s,'roots.push_back(b.key);','roots.push_back(b.key);}')
s=patch(s,'if(v!=d){\n                    auto w=cfg.wire(b.out_bytes);','if(v!=d&&(gate||x.download<j.due)){\n                    auto w=cfg.wire(b.out_bytes);')
s=patch(s,'p.good+=end<=j.due;', '''if(F.own&&!F.he)for(size_t r=count;r<p.actions.size();r++){
                    auto& ac=p.actions[r];auto& b=j.blocks[ac.block];
                    if(ac.download<j.due)arrived[{b.key,d}]=ac.download+(ac.site==d?0:cfg.wire(b.out_bytes)+cfg.prop);
                }
                p.good+=end<=j.due;''')
s=patch(s,'int calls=0,branches=0,groups=0;', '''int calls=0,branches=0,groups=0;
        if(mode=="heft"){
            // Independent forks ending at a fixed zero-work join.
            vector<Job> flat;vector<int> owner;vector<Time> up;
            for(int i=0;i<n;i++)for(auto b:jobs[i].blocks){
                auto& j=jobs[i];flat.push_back({j.dst,j.due,{b}});owner.push_back(i);
                Time w=0;
                for(int v=0;v<cfg.n;v++)w+=cfg.work(b,v)+(v==j.dst?0:cfg.prop+cfg.wire(b.out_bytes));
                up.push_back(w);
            }
            Order o(flat.size());iota(o.begin(),o.end(),0);
            stable_sort(o.begin(),o.end(),[&](int u,int v){return up[u]>up[v];});
            State base=original;for(auto& j:flat)base.budget-=j.blocks[0].cpu;
            auto p=Planner(flat,cfg,base,now,false,"flat").run(o,0);
            vector<Time> t(n,now);
            for(int i:o)t[owner[i]]=max(t[owner[i]],p.finish[i]);
            for(auto& act:p.actions)act.job=owner[act.job];
            p.finish=t;p.trials=1;p.good=0;
            for(int i=0;i<n;i++)p.good+=t[i]<=jobs[i].due;
            return p;
        }''')
s=patch(s,'Plan best=once(0,0);','''if(mode=="edfeft"||mode=="dynamic"||mode=="both"||mode=="pack"||mode=="hybrid"||mode=="safe"||mode=="greedy"||mode=="edfraw"){
            auto p=run(sorted(mode=="greedy"?0:1),mode=="pack"||mode=="both"||mode=="safe"||mode=="hybrid"?6:0,mode=="greedy"||mode=="edfraw");
            p.trials=1;return p;
        }
        Plan best=once(0,0);''')
(d/'policy.hpp').write_text(s)
exec(src('engine.py'))
