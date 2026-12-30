import sys,bz2,struct,zlib,time
r,w=sys.stdin.buffer,sys.stdout.buffer
n,=struct.unpack('!I',r.read(4))
assert 0<n<4000000
data=zlib.decompress(r.read(n))
assert len(data)==52*65536
w.write(b'OK');w.flush()
while True:
    h=r.read(4)
    if not h:break
    n,=struct.unpack('!I',h)
    assert n in (1,65536)
    b=r.read(n);assert len(b)==n
    if n==1:
        k=b[0];assert k<52
        b=data[k*65536:(k+1)*65536]
    t=time.process_time_ns()
    z=bz2.compress(b,compresslevel=1)
    w.write(struct.pack('!IQ',len(z),time.process_time_ns()-t)+z);w.flush()
