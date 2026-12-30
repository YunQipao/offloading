"""Local relay. Pass two configured SSH aliases and absolute project directories."""
import subprocess as sp,sys,os,shlex
a,b,pa,pb,*args=sys.argv[1:]
def cmd(host,path,file,more):
    return ['ssh','-T','-o','BatchMode=yes','-o','ServerAliveInterval=15',*shlex.split(host),'cd '+shlex.quote(path)+' && python3 -Bu cross/'+file+' '+shlex.join(more)]
r,w=os.pipe()
p=sp.Popen(cmd(b,pb,'worker.py',[]),stdin=r,stdout=sp.PIPE)
os.close(r)
try:
    file='runmulti.py' if args[0]=='multi' else 'client.py'
    t=sp.run(cmd(a,pa,file,args[1:] if file=='runmulti.py' else args),stdin=p.stdout,stdout=w)
    t.check_returncode()
finally:
    os.close(w)
    p.stdout.close()
    assert p.wait(timeout=20)==0
