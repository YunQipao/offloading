import sys,time,os,struct,zlib
from pathlib import Path
folder,seed,count,batches=sys.argv[1:]
d=Path('results')/folder
d.mkdir()
t=time.monotonic()
b=zlib.compress(Path("bin/corpus").read_bytes()[:52*65536],1)
sys.stdout.buffer.write(struct.pack('!I',len(b))+b);sys.stdout.buffer.flush()
assert sys.stdin.buffer.read(2)==b'OK'
(d/'setup.csv').write_text('bytes,seconds\n%d,%.6f\n'%(len(b)+4,time.monotonic()-t))
os.execv('bin/multi/bench',['bin/multi/bench','bin/corpus',seed,count,str(d),batches])
