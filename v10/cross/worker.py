"""Read one length-prefixed job at a time over a private SSH stdio pipe."""
import sys,struct,time,bz2
r=sys.stdin.buffer
w=sys.stdout.buffer
while True:
    h=r.read(4)
    if not h:break
    n,=struct.unpack('!I',h)
    if not n:break
    assert n<=1048576
    x=r.read(n)
    assert len(x)==n
    t=time.process_time_ns()
    z=bz2.compress(x,compresslevel=1)
    w.write(struct.pack('!IQ',len(z),time.process_time_ns()-t)+z)
    w.flush()
