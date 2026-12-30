s=(d/'bench.cpp').read_text()
s=patch(s,"name=label.substr(0,label.find('_'));",'''name=label.substr(0,label.find('_'));
        F=Flags{};F.init(label,name,cache,gate,slow);
        he::ws=F.own?5.:25.;''')
s=patch(s,'if(++a.history[k]<2)return;', '''++a.history[k];
            if(!F.own&&a.history[k]<2)return;
            if(F.own&&F.he&&adv.slot>12&&!(adv.want[k]&(1u<<e.dst)))return;''')
s=patch(s,'if(slow){','if(slow){')
s=patch(s,'if(!a.store.count(r.first)&&a.history.at(r.first)>r.second){','''if(!a.store.count(r.first)&&a.history.at(r.first)>r.second){
                    if(F.own&&F.he&&!(adv.want[r.first]&(1u<<d)))continue;''')
s=patch(s,'auto it=min_element(a.store.begin(),a.store.end(),[](auto&u,auto&v){return u.second.stamp<v.second.stamp;});','''auto it=min_element(a.store.begin(),a.store.end(),[&](auto&u,auto&v){
                if(F.option=="lfu"||F.option=="density"){
                    auto score=[&](auto& z){return double(a.history.at(z.first))/(F.option=="lfu"?1:z.second.bytes);};
                    if(score(u)!=score(v))return score(u)<score(v);
                }
                if(F.own&&F.ama)return u.second.expire<v.second.expire;
                return u.second.stamp<v.second.stamp;
            });''')
s=patch(s,'for(auto&j:jobs)for(auto&b:j.blocks){','''if(F.own&&F.zhu&&F.option!="reuse"&&!F.dup&&F.option!="onlyreuse")s.live.clear();
            map<int,unsigned> paid;
            if(F.own&&F.he){adv.prepare(jobs,at,name,cc);F.placement.clear();}
            for(int i=0;i<int(jobs.size());i++){
              auto& j=jobs[i];Time longest=0;
              for(auto& b:j.blocks)longest=max(longest,b.cpu);
              for(int k=0;k<int(j.blocks.size());k++){
                auto& b=j.blocks[k];''')
s=patch(s,'Time w=(1000LL*c.ratio[j.dst]+999)/1000;', '''int site=j.dst;
                if(F.own){
                    if(F.he){
                        int cl=b.key%125/25;
                        site=F.placement[{i,k}]=adv.route(j.dst,cl);
                        if(!adv.solution.y[cl*10+site])continue;
                    }else{
                        if(F.zhu&&Time(j.blocks.size())*1000>longest)continue;
                        if(paid.count(b.key)){b.mask=paid.at(b.key);continue;}
                    }
                }
                Time w=(1000LL*c.ratio[site]+999)/1000;''')
s=patch(s,'auto&cpu=s.res[3*j.dst]','auto&cpu=s.res[3*site]')
s=patch(s,'            }\n            advance(ready);','''                if(F.own&&!F.he)paid[b.key]=b.mask;
              }
            }
            advance(ready);''')
s=patch(s,'adv.prepare(jobs,at,name,cc);Planner planner','''if(!(F.own&&F.he))adv.prepare(jobs,at,name,cc);
            Planner planner''')
s=patch(s,'if(fin!=INF&&cache)','if(fin<=j.due&&cache&&!F.own)')
s=patch(s,'m.dec.push_back(ns(start));','''if(F.own)for(auto act:p.actions)if(!act.hit&&act.parent==-1){
                auto b=jobs[act.job].blocks[act.block];
                events.push({act.start+c.work(b,act.site),act.site,b.key,b.out_bytes,false});
            }
            m.dec.push_back(ns(start));''')
s=patch(s,'if(fin!=INF){assert','if(fin<=j.due){assert')
s=patch(s,'assert(!gate||m.n==m.good+m.rejected);','''assert(!gate||m.n==m.good+m.rejected);
        assert(gate||!m.rejected);assert(F.dup||!m.extra);
        assert(F.share||!m.join);assert(F.group||!m.groups);
        assert(cache||(!m.hit&&!m.query&&!m.written));
        if(F.own)assert(m.trial==m.batches&&!m.groups&&!m.branches);''')
(d/'bench.cpp').write_text(s)
subprocess.run('g++ -O3 -std=c++17 -Wall -I../v9/src bin/sim/bench.cpp -o bin/sim/bench'.split(),check=True)
