 // Executed as part of Road. All alternatives start from the same committed state.
 using Plan=map<int,int>;
 struct Candidate {int key,site,cover; i64 arrival;};
 static bool preferred(const Candidate&a,const Candidate&b){
  return make_tuple(-a.cover,a.arrival,a.key,a.site)<make_tuple(-b.cover,b.arrival,b.key,b.site);
 }
 void countLinks(const Jobs&q,const Result&r){
  if(links.empty())return;
  vector<int> use(q.size(),0);
  for(auto [j,cross]:links)use[j]=max(use[j],1+int(cross));
  for(unsigned t=0;t<q.size();t++)if(r.finish[t]<=q[t].due){
    linkedOn+=use[t]>0;crossOn+=use[t]>1;
  }
 }
 vector<Candidate> shortlist(){
   // Score all legal locations per missing key using the first visible late
   // reference's CPU calendar. Link reservations and competing jobs are
   // included in the following full replay, not in this optimistic bound.
   vector<Candidate> choices;
   map<int,vector<const typename Scheduler<M>::Miss*>> group;
   for(auto &m:missing)group[m.k].push_back(&m);
   for(auto &entry:group){
    const auto&g=entry.second; const auto&m=*g.front();
    Candidate a={m.k,-1,0,0},b=a;
    for(int v=0;v<net.nodes;v++){
     if(v==m.avoid)continue;
     Candidate c={m.k,v,0,0};
     for(auto u:g){
       i64 at=m.ready[v]+(v==u->d?0:net.wire(m.kb)+net.prop[u->d]);
       if(at<=u->due){c.cover++;c.arrival+=at;}
     }
     if(!c.cover)continue;
     if(preferred(c,a)){b=a;a=c;}else if(preferred(c,b))b=c;
    }
    if(a.site>=0)choices.push_back(a);
    if(b.site>=0)choices.push_back(b);
   }
   sort(choices.begin(),choices.end(),preferred);
   return choices;
 }
 Result placement(const Jobs&q,i64 now,const Order&o,int mode){
   site.clear();proposing=true;capture=true;
   Result best(q.size()),alt(q.size());int tries=0;
   auto play=[&](Result&x){
     trial=st;schedule(trial,q,o,mode,2,now,x,nullptr);tries++;
   };
   play(best);
   if(missing.empty()||best.score.on==(i64)q.size()){
     countLinks(q,best);swap(st,trial);best.tries=1;return best;
   }
   auto orig=best.score;
   Plan chosen=site;
   // Each committed addition must improve actual on-time count after conflicts.
   if(config.search==3){
     proposing=false;capture=false;play(alt);
     if(alt.score.on>orig.on)best=alt;
     else{proposing=true;play(best);}
     swap(st,trial);countLinks(q,best);best.tries=tries;return best;
   }
   vector<Candidate> initial;
   vector<pair<int,int>> doubles;
   for(int pass=0;pass<3;pass++){
     auto cc=shortlist();capture=false;
     if(pass==0&&config.search==2){
       initial=cc;
       map<int,vector<int>> byjob;
       for(const auto&m:missing)byjob[m.j].push_back(m.k);
       for(auto &x:byjob)if(x.second.size()==2)doubles.emplace_back(x.second[0],x.second[1]);
     }
     Plan next=chosen;auto target=best.score;
     for(unsigned i=0;i<min<size_t>(6,cc.size());i++){
       auto c=cc[i];site=chosen;site[c.key]=c.site;play(alt);tried++;
       if(alt.score.on>best.score.on&&better(alt.score,target)){
          target=alt.score;next=site;
       }
     }
     if(target.on<=best.score.on)break;
     chosen=site=next;capture=true;play(best);positive++;
     if(best.score.on==(i64)q.size()||missing.empty())break;
   }
   if(config.search==2 && !initial.empty()){
     capture=false;
     // Change one opening's location or replace a chosen group, and try
     // complementary pairs for jobs with two missing blocks.
     Plan next=chosen;auto target=best.score;
     auto attempt=[&](const Plan&x){
       if(x==chosen)return;
       site=x;play(alt);tried++;
       if(alt.score.on>best.score.on&&better(alt.score,target)){
        target=alt.score;next=site;
       }
     };
     int tests=0;
     if(best.score.on<(i64)q.size()){
      for(auto pair:doubles){
       Plan x=chosen;bool ok=true;
       for(int k:{pair.first,pair.second})if(!x.count(k)){
        auto it=find_if(initial.begin(),initial.end(),[&](auto c){return c.key==k;});
        if(it==initial.end()){ok=false;break;}
        x[k]=it->site;
       }
       if(ok){attempt(x);if(++tests>=3)break;}
      }
      for(auto [k,node]:chosen){
       if(tests>=9)break;
       for(auto c:initial){
        if(chosen.count(c.key)&&c.key!=k)continue;
        Plan x=chosen;x.erase(k);x[c.key]=c.site;
        if(x==chosen)continue;
        attempt(x);if(++tests>=9)break;
       }
      }
     }
     if(target.on>best.score.on){swaps++;chosen=site=next;play(best);}
   }
   // Same-batch safeguard. The v2 first-trigger alternative is legal and
   // evaluated on today's visible jobs, with no knowledge of future epochs.
   proposing=false;capture=false;play(alt);
   if(alt.score.on>orig.on&&better(alt.score,best.score)){
      best=alt;
   }else{
      site=chosen;proposing=true;play(alt);
      assert(alt.finish==best.finish&&alt.score.rank()==best.score.rank());
   }
   assert(best.score.on>=orig.on);
   if(best.score.opens)assert(best.score.on>orig.on);
   swap(st,trial);countLinks(q,best);best.tries=tries;
   return best;
 }
