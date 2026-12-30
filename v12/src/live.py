from pathlib import Path
import json,sys,subprocess
tag=sys.argv[1]
spec=json.loads(Path('protocol.json').read_text())[tag]
remote=tag not in ('local','confirm')
def swap(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def read(f):return Path(f).read_text()
build=read('../v10/live/build.py').split('subprocess.run(')[0]
exec(swap(build,"Path('src/guard.inc')","Path('../v10/src/guard.inc')"),{})
p=Path('bin')
h=read(p/'policy.hpp')
h=swap(h,'struct Planner{','inline std::array<int,32> positive_delta{};\ninline bool disableCopy=false;\nstruct Planner{')
h=swap(h,'mode!="none"&&mode!="edf0"','!disableCopy&&mode!="none"&&mode!="edf0"')
h=swap(h,'Plan best=once(0,0);',read('src/short.inc')+'\n        Plan best=once(0,0);')
(p/'policy.hpp').write_text(h)
if remote:
    g=read('../v10/cross/multi.py').split('subprocess.run(')[0].replace("Path('live/predict.hpp')","Path('../v10/live/predict.hpp')")
    g=swap(g,'if(mode!=0)link=', 'link=')
    exec(g,{})
    p=p/'multi'
else:(p/'predict.hpp').write_text(read('../v10/live/predict.hpp'))
# Feedback is logged at every local completion. Admission uses calibration
# unless testing a historical load-dependent policy.

s=read(p/('run.cpp' if remote else 'live.cpp'))
s=swap(s,'est.mode=arm=="cold"?0:arm=="fixed"?1:arm=="pooled"?3:2;', 'est.mode=(arm=="online"||arm=="old")?2:0;')
s=swap(s,'b.issued=now();','Ref seen[K]{};b.issued=now();')
s=swap(s,'b.query[j][m]=add(ASK,k,d,d,input[k]);store[d].freq[k]++;','''store[d].freq[k]++;
            bool combine=arm!="direct"&&arm!="old"&&arm!="online";
            if(combine&&seen[k]){b.query[j][m]=seen[k];continue;}
            b.query[j][m]=seen[k]=add(ASK,k,d,d,input[k]);
            if(arm!="fifo"){
                auto fresh=prev(ops.end());
                auto pos=find_if(ops.begin(),fresh,[&](auto& op){return op.kind==PACK&&!op.active&&op.u==d;});
                if(pos!=fresh)ops.splice(pos,ops,fresh);
            }''')
s=swap(s,'assert(count[ASK]==T(f.size())*J*H);','assert(count[ASK]>0&&count[ASK]<=T(f.size())*J*H);')
a=s.index('string name=arm');b=s.index('auto p=top9::choose',a)
s=s[:a]+'''string name=arm=="direct"||arm=="online"||arm=="shared"?"direct":
                    arm=="old"?"adaptive":arm=="one"||arm=="norisk"?arm:"lite";
        top9::disableCopy=arm=="nocopy";
        if(name=="lite"){
            int old=est.mode;est.mode=2;
            for(int v=0;v<N;v++)top9::positive_delta[v]=max(0,int(1000*est.factor(v,load)+.5)-ratios[v]);
            est.mode=old;
        }
        '''+s[b:]
s=s[:s.index('    for(string a:')]+'''    for(string a:{'''+','.join(json.dumps(x) for x in spec['arms'].split())+'''})menu.emplace_back(a,true);
'''+s[s.index('    T base=ns();'):]
s=swap(s,'order(726368)' if remote else 'order(726310)','order(527012)' if tag!='confirm' else 'order(527013)')
(p/'test.cpp').write_text(s)
out=p/'bench'
subprocess.run(['g++','-O3','-Wall','-std=c++17','-Ibin','-I../v9/src','-I../v9/live',str(p/'test.cpp'),'-o',str(out),'-lbz2','-lz'],check=True)
if not Path('bin/corpus').exists():
    with open('bin/corpus','wb') as f:
        subprocess.run(['gzip','-cd',*['../v7/results/'+n+'_scores.csv.gz' for n in ['Main','Budget','Transfer']]],stdout=f,check=True)
if not remote:
    dest=Path('results')/tag
    dest.mkdir()
    subprocess.run([str(out),'bin/corpus',str(spec['seed']),str(spec['count']),str(dest),str(spec['batches'])],check=True)
