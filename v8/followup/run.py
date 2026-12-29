"""Exploratory only. Separate controller and unseen streams. Run inside v8/."""
from pathlib import Path
import sys,os,random,subprocess,shutil
import numpy as np
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'src')
from analyze8 import interval
F=Path('followup')
D=F/'scratch'
def edit(f,x,y):
    p=D/f
    s=p.read_text()
    assert s.count(x)==1,x
    p.write_text(s.replace(x,y))
def build():
    shutil.copytree('bin/include',D,dirs_exist_ok=True)
    shutil.copyfile('src/bench8.cpp',D/'bench.cpp')
    edit('bench.cpp','net.strict=name=="strict";','net.strict=(name=="strict"||name=="lean_s"||name=="greedy_s");')
    edit('bench.cpp','auto config=make8(name);','auto config=make8(name=="greedy_s"?"greedy":name);')
    edit('engine8.hpp','void update(i64 t){','void update(i64 t){ if(arm.label=="disable" || (arm.label=="read" && t>=WARM))return;')
    edit('engine8.hpp','void finish(const Job& j){','void finish(const Job& j){ if(arm.label=="disable" || (arm.label=="read" && clock>=WARM))return;')
    edit('engine8.hpp','if(arm.mode=="off")return false;','if(arm.mode=="off" || arm.label=="disable" || (arm.label=="write" && t>=WARM))return false;')
    edit('controller.hpp','auto candidate=config.search==4',"""
     // Direct, one-pass automatic backup. The incumbent and its calendar
     // (keep) already exist from the ordering stage. No extra baseline replay.
     const bool direct=config.label=="direct" ||
          ((config.label=="lean"||config.label=="lean_s") &&
           (best.score.on+1==n || best.score.lateWait==1));
     auto once=[&](){
         site.clear();proposing=false;capture=false;trial=st;
         Result automatic(q.size());
         schedule(trial,q,winner,best.selected,2,now,automatic,nullptr);
         automatic.tries=1;swap(st,trial);return automatic;
     };
     auto candidate=direct?once():config.search==4""")
    edit('controller.hpp','if(config.search==4)assert(commit);','if(config.search==4&&!direct)assert(commit);')
    subprocess.run(['g++','-std=c++17','-O3','-I'+str(D),'-Isrc','-I../v7/src','-I../v6/src','-I../v5/src',str(D/'bench.cpp'),'-o',str(D/'bench')],check=True)
def case(item):
    s,profile,b=item
    methods='pace eco lean greedy direct strict lean_s greedy_s none write read disable'.split()
    random.Random(s*17+b).shuffle(methods)
    f=D/str(s)/profile/str(b)
    subprocess.run([str(D/'bench'),str(f),str(s),profile,str(b),'3600','24','100','-1','100','0','5','0','0',*methods],check=True)
    env=profile+'_'+str(b)+'_3600'
    a=pd.read_csv(f/f'scores_{env}_{s}.csv',dtype={'hash':str,'flag_check':str})
    assert a.method.tolist()==methods and a.hash.nunique()==1
    mask=np.fromfile(f/'private'/f'{env}_{s}.u32',dtype='<u4')
    assert len(mask)==a.n.iloc[0] and all(((mask>>i)&1).sum()==a.on_time.iloc[i] for i in range(len(a)))
    lean=(mask>>methods.index('lean'))&1
    a['rescued']=[int((lean>((mask>>i)&1)).sum()) for i in range(len(a))]
    a['harmed']=[int((lean<((mask>>i)&1)).sum()) for i in range(len(a))]
    return a
def run():
    build()
    jobs=[(s,p,b) for s in range(13100,13120) for p in ('stream','batch','burst','dense') for b in (5,10,25,100)]
    with ThreadPoolExecutor(int(os.environ.get('JOBS','4'))) as pool:
        a=pd.concat(list(pool.map(case,jobs)),ignore_index=True)
    a.to_csv(F/'streams.csv.gz',index=False,compression=dict(method='gzip',mtime=0))
def summarize():
    a=pd.read_csv(F/'streams.csv.gz',dtype={'hash':str,'flag_check':str})
    assert len(a)==20*16*12 and a.groupby(['seed','env']).hash.nunique().eq(1).all()
    a['on']=100*a.on_time/a.n
    a['mc']=(a.base_mc+a.extra_mc+a.pre_mc+a.lookup_mc)/a.requests
    a['kb']=(a.bg_kb+a.fg_kb)/a.requests
    a['write']=a.writes_kb/a.requests
    a['tests_job']=a.tests/a.requests
    a['lookup']=a.queries/a.requests
    assert a[a.method=='disable'][['queries','writes_kb','hits']].eq(0).all().all()
    a=a.set_index(['seed','env','method']).sort_index()
    ref=a.xs('lean',level='method')
    rows=[]
    for name in ['pace','eco','greedy','lean','direct','strict','greedy_s','lean_s','none','read','write','disable']:
        z=a.xs(name,level='method')
        assert (ref.on_time-z.on_time==z.rescued-z.harmed).all()
        v=z[['on','mc','kb','write','p95_ms','us_job','tests_job','plan_us_job','lookup']].mean().to_dict()
        x=ref if name not in ('strict','greedy_s','lean_s') else a.xs('lean_s',level='method')
        diff,lo,hi=interval((x.on-z.on).groupby(level=0).mean())
        v.update(method=name,base='lean' if x is ref else 'lean_s',delta_pp=diff,lo=lo,hi=hi)
        rows.append(v)
    pd.DataFrame(rows).to_csv(F/'table.csv',index=False,float_format='%.9g')
    x=a.xs('direct',level='method')
    y=a.xs('greedy',level='method')
    same=(x.flag_check==y.flag_check)&(x.mc==y.mc)&(x.kb==y.kb)&(x.write==y.write)
    print('Direct versus greedy matched traces',int(same.sum()),'of',len(x))
if __name__=='__main__':
    if '--run' in sys.argv:run()
    summarize()
