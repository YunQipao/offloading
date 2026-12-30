"""Separate sustained transport diagnostic. No policy scores."""
import threading,queue,sys,struct,bz2,csv
from time import perf_counter as now
from pathlib import Path
assert sys.argv[1]=='transport'
duration=int(sys.argv[2])
assert 10<=duration<=600
payload=Path('bin/corpus').read_bytes()
blocks=[payload[i:i+65536] for i in range(0,52*65536,65536)]
gold=[bz2.compress(b,compresslevel=1) for b in blocks]
tickets=queue.Queue()
window=threading.Semaphore(4)
start=now()
def send():
    try:
        i=0
        while True:
            window.acquire()
            t=now()-start
            if t>=duration:break
            b=blocks[i%52]
            tickets.put((i,t))
            sys.stdout.buffer.write(struct.pack('!I',len(b))+b)
            sys.stdout.buffer.flush()
            i+=1
        sys.stdout.buffer.write(struct.pack('!I',0))
        sys.stdout.buffer.flush()
    finally:tickets.put(None)
thread=threading.Thread(target=send,daemon=True)
thread.start()
with open('results/transport.csv','x') as f:
    out=csv.writer(f,lineterminator='\n')
    out.writerow(['seq','sent_s','received_s','service_ns','out_bytes'])
    while True:
        ticket=tickets.get()
        if ticket is None:break
        i,t=ticket
        n,c=struct.unpack('!IQ',sys.stdin.buffer.read(12))
        assert 0<n<=131072 and c>0
        z=sys.stdin.buffer.read(n);end=now()-start
        assert z==gold[i%52]
        out.writerow([i,t,end,c,n]);f.flush()
        window.release()
thread.join()
assert end>=duration-5
print('verified responses',i+1,'elapsed',end,file=sys.stderr)
