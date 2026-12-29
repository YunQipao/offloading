"""Generate v8 headers without changing an earlier version. Run from v8/."""
import sys,os,subprocess
from pathlib import Path
sys.path.insert(0,str(Path('../v7/src').resolve()))
import build7
from build7 import swap
I=Path('bin/include')
def make():
    build7.INC=I
    build7.headers()
    def put(name,s): (I/name).write_text(s)
    k=(I/'kernel.hpp').read_text()
    k=k.replace('M==10','M<=32').replace('uint16_t','uint32_t').replace('1<<d','1u<<d')
    k=swap(k,'bool B=false, shared=false;','bool B=false, shared=false; int factor=5; bool strict=false;')
    k=k.replace('5*(s.used+b.mc)','net.factor*(s.used+b.mc)')
    k=swap(k,'if(other<wait){','if(other<wait && (!net.strict || r->copy.end>now)){')
    put('kernel.hpp',k)
    c=(I/'controller.hpp').read_text()
    c=swap(c,'int guard=0;', 'int guard=0; bool edf=false,trim=false,single=false,adaptive=false; int limit=32;')
    c=swap(c,'for(int mode=0;mode<(config.menu?4:1);mode++){','for(int mode=config.edf?1:0;mode<(config.edf?2:(config.menu?4:1));mode++){')
    c=swap(c,'if(mode&&order==winner','if(num&&mode&&order==winner')
    c=swap(c,'if(config.search&&best.score.on<n){','if(config.search&&best.score.on<n&&(!config.trim||best.score.lateWait>0)){')
    put('controller.hpp',c)
    g=(I/'group.inc').read_text()
    g=swap(g,'site=sites;proposing=!automatic;', '''if(config.trim && (tests>=config.limit || (!automatic && tests==config.limit-1)))return;
      site=sites;proposing=!automatic;''')
    g=swap(g,'round<3 && !frontier.empty()', 'round<3 && (!config.trim||tests<config.limit-1) && !frontier.empty()')
    g=swap(g,'for(auto& g:by_job){','for(auto& g:by_job){if(config.single)break;')
    g=swap(g,'assert(tests<=32);','assert(tests<=config.limit);')
    g=swap(g,'int tests=0;\n   auto play=',"""int tests=0;
   // Only released jobs are used to select the cap. Reserve one replay for greedy.
   const int maxTests=config.adaptive?(q.size()>=size_t(net.nodes)?16:8):config.limit;\n   auto play=""")
    g=g.replace("tests>=config.limit","tests>=maxTests").replace("tests==config.limit","tests==maxTests").replace("tests<config.limit","tests<maxTests").replace("tests<=config.limit","tests<=maxTests")
    g=swap(g,'   vector<Candidate> initial;\n   for(int round=',"""   // A sole late job can only add one to the whole-task score. In the
   // adaptive mode try its automatic copy first and stop on full rescue.
   const bool one=config.adaptive && origin.score.on+1==i64(q.size());
   if(one){
       attempt({},true);
       if(best.score.on==i64(q.size())){
           swap(st,winner);links=best_links;countLinks(q,best);
           best.tries=tests;return best;
       }
   }
   vector<Candidate> initial;
   for(int round=""")
    g=swap(g,'   attempt({},true);\n   // Drop','   if(!one)attempt({},true);\n   // Drop')
    put('group.inc',g)
    e=Path('../v7/src/engine7.hpp').read_text()
    e=e.replace('Online<10>','Online<N8>').replace('array<i64,10>','array<i64,N8>').replace('array<Estimate,10>','array<Estimate,N8>').replace('array<int,10>','array<int,N8>').replace('array<Inbound,10>','array<Inbound,N8>').replace('nodes==10','nodes==N8').replace('reserve(10)','reserve(N8)').replace('d<10;','d<N8;').replace('v<10;','v<N8;').replace('1<<','1u<<')
    e=swap(e,'namespace seven {', '#ifndef N8\n#define N8 10\n#endif\nnamespace seven {')
    e=swap(e,'bool paced=arm.label=="pace";','bool light=w.config.trim; bool paced=arm.label=="pace"||light;')
    e=swap(e,'together=(together||remote<=cost)', '''// Small arrivals get independent paid lookups on slack links.
            // Coherent bulk arrivals retain a guarded synchronous decision.
            together=(together||((!light||arm.label=="oldgate")&&remote<=cost))''')
    e=swap(e,'if(omit.count(j.at))return;', 'if(omit.count(j.at)&&arm.label!="fill")return;')
    e=swap(e,'if(b.probe)return true;', '''if(b.probe)return true;
        if(w.config.trim && arm.label=="slack" && end+net.cpu(b.mc,d)>j.due)return false;''')
    e=swap(e,'auto r=w.run(q,t,step,true);','auto r=w.run(q,t,step,true); planNs+=w.tick.ns;planTimes.push_back(w.tick.ns);')
    e=swap(e,'i64 overhead=0;', 'i64 overhead=0,planNs=0,admitNs=0,refreshNs=0; vector<i64> planTimes;')
    e=swap(e,'overhead+=elapsed_ns(timer);','auto dur=elapsed_ns(timer);overhead+=dur;admitNs+=dur;')
    e=swap(e,'update(u);next+=interval;', 'auto mark=Clock::now();update(u);refreshNs+=elapsed_ns(mark);next+=interval;')
    e=swap(e,'if(smart)omit.insert(t);','if(smart)for(const auto& job:jobs)omit.insert(job.at);')
    put('engine8.hpp',e)
def compile_file(target):
    src='tests/' if target.endswith('_test') else 'src/'
    n=int(target[5:]) if target.startswith('scale') else 10
    name='bench8' if target.startswith('scale') else target
    subprocess.run([os.getenv('CXX','g++'),'-std=c++17','-O3','-DN8='+str(n),
        '-Ibin/include','-Isrc','-I../v7/src','-I../v6/src','-I../v5/src',src+name+'.cpp','-o','bin/'+target],check=True)
if __name__=='__main__':
    make()
    for target in sys.argv[1:]:compile_file(target)
