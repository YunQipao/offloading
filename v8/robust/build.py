"""Build a scoped sensitivity fork using v8's already generated headers."""
import os
from pathlib import Path
import hashlib
import shutil
import subprocess

B = Path('build')
B.mkdir(exist_ok=True)
for path in [*Path('../bin/include').glob('*'), Path('../src/bench8.cpp'),
             Path('../src/choice8.hpp'), Path('../../v7/src/common.hpp'),
             Path('../../v6/src/adaptive.hpp'), Path('../../v5/src/guard.hpp')]:
    shutil.copyfile(path, B/path.name)


def patch(filename, changes):
    p = B/filename
    s = p.read_text()
    for before, after in changes:
        assert s.count(before) == 1, (filename, before, s.count(before))
        s = s.replace(before, after)
    p.write_text(s)


patch('kernel.hpp', [
('struct Net{', '''struct Net{
    int input=0;
    bool sender=false;'''),
('array<array<i64,M>,M> wire{};', '''array<array<i64,M>,M> wire{};
    array<i64,M> tx{},tx_busy{};
    i64 uploaded=0,copy_up=0,sender_delay=0;'''),
('return max(t,s.wire[net.shared?d:v][d])+net.wire(kb)+net.prop[d];',
 '''return max({t,s.wire[net.shared?d:v][d],s.tx[v]})+net.wire(kb)+net.prop[d];
    }
    i64 ready(const State<M>&s,int d,int v,i64 t)const{
        return net.input?arrive(s,d,v,t,net.input):t;'''),
('i64 start=max(t,s.wire[net.shared?d:v][d]),b=start+net.wire(kb);',
 '''i64 earliest=max(t,s.wire[net.shared?d:v][d]);
        i64 tx_end=s.tx[v],start=max(earliest,tx_end),b=start+net.wire(kb);
        if(net.sender){
            assert(start>=s.tx[v]);
            s.tx[v]=b;s.tx_busy[v]+=b-start;s.sender_delay+=start-earliest;
            assert(b>=s.tx_busy[v]);
        }'''),
('prior-max(t,s.bg_start[d])','prior-max({t,s.bg_start[d],tx_end})'),
('i64 t=max(now,s.cpu[v])','i64 t=max(ready(s,d,v,now),s.cpu[v])'),
('const Block&b,int app,bool copy,Costs&c,Recorder* a){',
 '''const Block&b,int app,bool copy,Costs&c,Recorder* a,int d,i64 t){
        if(net.input && d!=lane.v){
            i64 input_end=send(s,d,lane.v,t,net.input,c,a);
            assert(input_end<=lane.start);
            s.uploaded+=net.input;
            if(copy)s.copy_up+=net.input;
        }'''),
('i64 t0=max(t,s.cpu[v])','i64 t0=max(ready(s,d,v,t),s.cpu[v])'),
('item.ready[w]=max(t,s.cpu[w])','item.ready[w]=max(ready(s,d,w,t),s.cpu[w])'),
('start(s,z,x,b,q.app,false,c,a);','start(s,z,x,b,q.app,false,c,a,d,t);'),
('start(s,tmp,x,b,q.app,false,c,a);','start(s,tmp,x,b,q.app,false,c,a,d,t);'),
('start(s,r->copy,x,b,q.app,true,c,a);\n                    return deliver(s,x.finish',
 'start(s,r->copy,x,b,q.app,true,c,a,d,t);\n                    return deliver(s,x.finish'),
('start(s,r->copy,x,b,q.app,true,c,a);','start(s,r->copy,x,b,q.app,true,c,a,d,t);'),
])
patch('protect.hpp', [
 ('i64 delta=tail(x.cpu[v],baseline.cpu[v]);','''i64 delta=tail(x.cpu[v],baseline.cpu[v]);
            if(net.sender){
                i64 delay=tail(x.tx[v],baseline.tx[v]);
                sum+=delay;peak=max(peak,delay);
            }''')])
patch('engine8.hpp', [
 ('i64 arrival=max(lane(d),t)+net.wire(b.kb)+net.prop[d];','''i64 arrival=LLONG_MAX;
                    for(unsigned mask=b.cached;mask;mask&=mask-1)
                        arrival=min(arrival,w.arrive(w.st,__builtin_ctz(mask),d,t,b.kb));'''),
 ('max(w.st.cpu[d],lane(d))-t','max({w.st.cpu[d],lane(d),w.st.tx[d]})-t')])
# Limit scope to the five v8-native policies. Remove unrelated algorithm includes.
bench = B/'bench8.cpp'
bench.write_text(bench.read_text().replace('#if N8==10','#if 0'))
patch('bench8.cpp', [
 ('net.B=true;', '''net.input=stoi(getenv("INPUT_KB"));net.sender=stoi(getenv("SEND_LIMIT"));
        assert(net.input>=0);net.B=true;'''),
 ('int seed,cap;', 'int seed,cap; i64 uploaded=0,copy_up=0,sender_delay=0;'),
 ('flag_check\\n','flag_check,input_kb,copy_input_kb,sender_delay_us\\n'),
 ('<<flagHash<<"\\n";','<<flagHash<<","<<uploaded<<","<<copy_up<<","<<sender_delay<<"\\n";'),
 ('m.fg_kb=s.all_tx;', '''uploaded=s.uploaded;copy_up=s.copy_up;sender_delay=s.sender_delay;
        auto total_tx=accumulate(s.tx_busy.begin(),s.tx_busy.end(),0LL);
        auto total_rx=accumulate(s.busy_us.begin(),s.busy_us.end(),0LL);
        assert(total_tx==(net.sender?total_rx:0));
        assert(copy_up<=uploaded&&uploaded<=s.all_tx);
        m.fg_kb=s.all_tx;'''),
 ('string label=argv[i];','''string label=argv[i];
        assert(label=="eco"||label=="pace"||label=="none"||label=="greedy"||label=="edf");''')])
(B/'sources.sha256').write_text(''.join(
    hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n'
    for path in sorted(B.glob('*')) if path.suffix in {'.cpp','.hpp','.inc'}))
for src, exe in [(bench,'panel'), ('test.cpp','test')]:
    subprocess.run([os.getenv('CXX','g++'),'-std=c++17','-O3','-DN8=10','-Ibuild',src,'-o',B/exe],check=True)
subprocess.run([B/'test'],check=True)
