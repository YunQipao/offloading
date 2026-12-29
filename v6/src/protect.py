"""Inject the v6 guarded search into v5's controller and v4's group code."""

SEARCH = r"""
 TailRisk<M> tail;
 Result guarded_search(const Jobs& q,i64 now,const Order& order,int mode,
                       i64 release,i64 gap){
   assert(config.guard==4 || (config.guard==0 && !config.protect));
   assert(config.protect==(config.guard==4));
   Result origin(q.size()),alt(q.size());
   int tests=0;
   auto play=[&](Result& x){
     trial=st;schedule(trial,q,order,mode,2,now,x,nullptr);++tests;
     assert(5*trial.used<=trial.budget);
   };
   site.clear();proposing=true;capture=true;play(origin);
   if(missing.empty() || origin.score.on==(i64)q.size()){
      countLinks(q,origin);swap(st,trial);origin.tries=1;return origin;
   }

   // Keep a snapshot of an admitted winner. First-trigger and explicit-site
   // replays can differ on already-late jobs, so never reconstruct its calendar.
   Result best=origin;
   auto best_links=links;
   auto frontier=missing;
   State<M> winner;
   Plan chosen;
   using Rank=tuple<i64,int,i64,i64,i64,double,i64,i64>;
   Rank incumbent{};
   bool any_gain=false;
   auto attempt=[&](const Plan& sites,bool automatic=false){
      site=sites;proposing=!automatic;capture=true;play(alt);++tried;
      TaskDelta delta(q,origin,alt);
      const int gain=delta.rescued-delta.harmed;
      if(gain<=0)return;
      any_gain=true;
      double charge=0;
      if(config.guard==4){
          auto risk=tail.quote(trial,keep,net,release,gap,gain);
          if(!risk.allow)return;
          charge=risk.cost;
      }
      auto& a=alt.score;
      Rank r{-gain,delta.harmed,a.opens,a.extra,delta.peak,charge,a.lat,a.tx};
      if(!(r<incumbent))return;
      incumbent=r;best=alt;winner=trial;best_links=links;frontier=missing;
      chosen.clear();
      for(const auto& z:trial.live)if(z.copy.node>=0){
          const auto* old=st.get(z.key,false);
          if(!old || old->copy.node<0)chosen[z.key]=z.copy.node;
      }
      assert(i64(chosen.size())==a.opens);
   };
   // Expand a frozen frontier. Bundles can rescue a task whose individual
   // missing blocks would each have zero marginal on-time gain.
   vector<Candidate> initial;
   for(int round=0;round<3 && !frontier.empty() && best.score.on<(i64)q.size();++round){
      const auto frontier_copy=frontier;missing=frontier_copy;
      auto cc=shortlist();
      if(round==0)initial=cc;
      if(cc.empty())break;
      const Plan base=chosen;
      auto before=incumbent;
      map<int,int> primary;
      for(auto c:cc)primary.emplace(c.key,c.site);
      for(unsigned i=0;i<min<size_t>(6,cc.size());i++){
          Plan candidate=base;
          candidate[cc[i].key]=cc[i].site;
          attempt(candidate);
      }
      map<int,vector<int>> by_job;
      for(const auto& item:frontier_copy)by_job[item.j].push_back(item.k);
      set<Plan> seen;
      for(auto& g:by_job){
          const auto& keys=g.second;
          if(keys.size()<2 || keys.size()>3)continue;
          Plan bundle=base;
          for(int k:keys)if(primary.count(k))bundle[k]=primary.at(k);
          if(bundle.size()!=base.size()+keys.size() || !seen.insert(bundle).second)continue;
          attempt(bundle);
          if(seen.size()==2)break;
      }
      if(before==incumbent)break;
      ++positive;
   }
   // The old first-trigger is itself subject to the same whole-job audit.
   attempt({},true);
   // Drop a copy (including those opened by the automatic fallback), then
   // try the alternative station for each remaining key, within six replays.
   if(!chosen.empty()){
      auto before=incumbent;
      const Plan frozen=chosen;
      int left=6;
      for(auto [key,node]:frozen){
          if(!left)break;
          Plan small=chosen;
          if(small.size()<2)break;
          small.erase(key);attempt(small);--left;
      }
      for(auto c:initial){
          if(!left)break;
          if(!chosen.count(c.key) || chosen.at(c.key)==c.site)continue;
          Plan moved=chosen;moved[c.key]=c.site;
          attempt(moved);--left;
      }
      swaps+=before!=incumbent;
   }
   if(best.score.on>origin.score.on)swap(st,winner);
   else if(any_gain)++tick.offers; // All gains vetoed. Accepted gains counted outside.
   links=best_links;countLinks(q,best);
   assert(tests<=32);
   best.tries=tests;return best;
 }
"""


def patch(controller: str, group: str) -> tuple[str, str]:
    def replace(text, old, new):
        if text.count(old) != 1:
            raise ValueError(f'unexpected controller layout at {old}')
        return text.replace(old, new)
    controller = replace(controller, '#include "guard.hpp"',
                         '#include "guard.hpp"\n#include "protect.hpp"')
    controller = replace(controller, 'if(config.search&&config.protect){',
                         '''if(config.search && config.guard==4)tail.record(q,net,release,cadence);
   if(config.search&&config.protect&&config.guard!=4){''')
    controller = replace(controller, 'auto candidate=placement(q,now,winner,best.selected);',
                         '''auto candidate=config.search==4
       ? guarded_search(q,now,winner,best.selected,release,cadence)
       : placement(q,now,winner,best.selected);''')
    controller = replace(controller, 'if(config.guard){', '''if(config.guard==4){
         assert(config.protect);
         auto quote=tail.quote(st,keep,net,release,cadence,candidate.score.on-best.score.on);
         commit=quote.allow;
         if(config.search==4)assert(commit);
       } else if(config.guard){''')
    return controller, group + '\n' + SEARCH
