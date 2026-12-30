"""Generate a variant of the C++ runtime with the last PACK worker on the other host."""
from pathlib import Path
import subprocess
d=Path('bin/multi')
d.mkdir(exist_ok=True,parents=True)
def sub(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
s=Path('../v9/live/runtime.hpp').read_text()
s=sub(s,'N=10,K=52','N=4,K=52')
s=sub(s,'void loop(int fd){',r'''
void pipe_all(int fd,char* p,size_t n,bool sending){
    while(n){
        auto m=sending?write(fd,p,n):read(fd,p,n);
        if(m<0&&errno==EINTR)continue;
        assert(m>0);p+=m;n-=m;
    }
}
void loop(int fd,int site){''')
s=sub(s,'else {assert(h.kind==0);z=compress_block(b);}',r'''else if(site==N-1){
            assert(h.kind==0);
            uint32_t n=htonl(B);
            pipe_all(1,(char*)&n,4,true);pipe_all(1,b.data(),B,true);
            pipe_all(0,(char*)&n,4,false);
            uint64_t c;pipe_all(0,(char*)&c,8,false);
            h.spent=be64toh(c);assert(h.spent>0);
            auto size=ntohl(n);assert(size>0&&size<=B*2);
            z.resize(size);pipe_all(0,z.data(),size,false);
        }else {assert(h.kind==0);z=compress_block(b);}''')
s=sub(s,'h.spent=cpu()-at;h.len=z.size();','if(site!=N-1||h.kind!=0)h.spent=cpu()-at;\n        h.len=z.size();')
s=sub(s,'loop(p[1]);','loop(p[1],v);')
(d/'runtime.hpp').write_text('#include <endian.h>\n'+s)
s=Path('live/predict.hpp').read_text()
s=sub(s,'int mode=0;','int mode=0;double link=12.;T remote=0,remote_us=0,returned=0,remote_cpu=0;')
s=sub(s,'if(mode==0)return 1;','if(v==N-1)return link;\n        if(mode==0)return 1;')
s=sub(s,'int i=band(load);','''if(v==N-1){
            ++remote;remote_us+=duration;
            if(mode!=0)link=.8*link+.2*clamp(double(duration)/cost[k],3.,50.);
            --executing;return;
        }
        int i=band(load);''')
(d/'predict.hpp').write_text(s)
s=Path('bin/machine.hpp').read_text()
s=sub(s,'if(o.kind==PACK)est.complete','if(o.kind==PACK&&o.u==N-1){est.returned+=o.len;est.remote_cpu+=h.spent;}\n        if(o.kind==PACK)est.complete')
(d/'machine.hpp').write_text(s)
s=Path('bin/live.cpp').read_text()
s=sub(s,'RNG order(726310);','RNG order(726368);')
s=sub(s,'j%6','j%4')
s=sub(s,'job.due=b.at+base*(17+4*draw(g,0,2))/10;','job.due=b.at+90000+30000*draw(g,0,2);')
s=sub(s,'light,mid,high','light,mid,high,rpcs,rpc_time_us,rpc_out,rpc_cpu_ns')
s=sub(s,'<<r.est.seen[2]<<',"""<<r.est.seen[2]<<','<<r.est.remote<<','<<r.est.remote_us<<','<<r.est.returned<<','<<r.est.remote_cpu<<""")
s=sub(s,'{"cold","fixed","pooled","direct","ar","guard","bounded","budget"}','{"cold","direct","guard","bounded","budget"}')
(d/'run.cpp').write_text(s)
subprocess.run('g++ -O3 -Wall -std=c++17 -Ibin -I../v9/src bin/multi/run.cpp -o bin/multi/bench -lbz2 -lz'.split(),check=True)
