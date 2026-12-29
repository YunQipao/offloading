"""Instrument copies only. An upstream layout change fails loudly."""
from pathlib import Path
import shutil,hashlib,subprocess,os
p=Path('tmp/include')
p.mkdir(parents=True,exist_ok=True)
for src in Path('../bin/include').iterdir():
    if src.is_file():shutil.copyfile(src,p/src.name)
def patch(file,old,new):
    f=p/file
    text=f.read_text()
    assert text.count(old)==1,old
    f.write_text(text.replace(old,new))
# Reuse the full bench8 workload generator and discard the main panel writer.
src=Path('../src/bench8.cpp').read_text()
init=src[src.index('struct Experiment {'):src.index('        flags.resize(at.size());')]
gen=src[src.index('    void generate('):src.index('    void paper(')]
(p/'experiment.hpp').write_text(init+'    }\n'+gen+'};\n')
# Window busy time integrates accepted intervals only. All trial-state
# accounting follows normal State copy/swap; rejected proposals disappear.
k='kernel.hpp'; e='engine8.hpp'
patch(k,'template<int M>struct State{','''inline i64 window_busy(i64 a,i64 b){
    assert(a<b);
    return max(0LL,min(624*SECOND,b)-max(48*SECOND,a));
}
template<int M>struct State{
    array<i64,M> core_busy{},link_busy{},billed_mc{};''')
patch(k,'s.busy_us[d]+=b-start;','s.busy_us[d]+=b-start;s.link_busy[d]+=window_busy(start,b);')
patch(k,'s.cpu[lane.v]=lane.end;','''s.cpu[lane.v]=lane.end;
        s.core_busy[lane.v]+=window_busy(lane.start,lane.end);
        s.billed_mc[lane.v]+=b.mc;''')
patch(e,'namespace seven {','#include "bound.hpp"\nnamespace seven {')
patch(e,'struct Inbound{','struct Inbound{\n    i64 link_busy=0;')
patch(e,'busy=nic;work+=n.wire(kb);','busy=nic;work+=n.wire(kb);link_busy+=window_busy(start,nic);')
patch(e,'struct Engine{','''struct Engine{
    bool reject=false;
    vector<unsigned char> blocked;
    i64 paid_rejected=0;''')
patch(e,'w.st.cpu[d]=max(w.st.cpu[d],t)+net.cpu(25,d);','''w.st.cpu[d]=max(w.st.cpu[d],t)+net.cpu(25,d);
                w.st.core_busy[d]+=window_busy(w.st.cpu[d]-net.cpu(25,d),w.st.cpu[d]);
                w.st.billed_mc[d]+=25;''')
patch(e,'ids.push_back(e.index);q.push_back(j);','''blocked.at(e.index)=gate::impossible(j,t,net,w.st);
            if(reject&&blocked[e.index]){
                paid_rejected+=e.queries;
                paid-=e.queries;
                continue;
            }
            ids.push_back(e.index);q.push_back(j);''')
patch(e,'        array<i64,N8> before{};','        if(q.empty())return;\n        array<i64,N8> before{};')
inputs=[Path('../src/bench8.cpp'),Path('../src/choice8.hpp'),*sorted(Path('../bin/include').iterdir()),
        *[Path(x) for x in ('build.py','bound.hpp','stress.cpp')]]
Path('tmp/source.sha256').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f)+'\n' for f in inputs))
subprocess.run([os.getenv('CXX','g++'),'-O3','-std=c++17','-DN8=10','-I.','-Itmp/include','-I../src',
                '-I../../v7/src','-I../../v6/src','-I../../v5/src','stress.cpp','-o','tmp/stress'],check=True)
