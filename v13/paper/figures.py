"""Rebuild paper figures from frozen records. reportlab >=4, no TeX graphics deps."""
import csv,json,math
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
import reportlab
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
for font in ['Vera','VeraBd']:
    pdfmetrics.registerFont(TTFont(font,str(Path(reportlab.__file__).parent/'fonts'/(font+'.ttf'))))
F=Path('figures')
F.mkdir(exist_ok=True)
def read(p):
    with open(p) as f:return list(csv.DictReader(f))
T=Path('../results/tables')
blue='#145A80';red='#B1441A';teal='#087C6A';ink='#17344A';gray='#536574';pale='#D6DFE5';orange='#D48A30'
W=250
def start(name,h):
    global p,H
    H=h;p=Canvas(str(F/(name+'.pdf')),pagesize=(W,H),invariant=1)
    p.setTitle(name);p.setAuthor('Anonymous')
def txt(x,y,t,f=8,c=ink,align='',bold=False):
    p.setFillColor(HexColor(c));p.setFont('VeraBd' if bold else 'Vera',f)
    fn={'r':p.drawRightString,'c':p.drawCentredString}.get(align,p.drawString)
    fn(x,H-y,t)
def line(x1,y1,x2,y2,c=ink,w=.6,d=None):
    p.setStrokeColor(HexColor(c));p.setLineWidth(w);p.setDash(d or []);p.line(x1,H-y1,x2,H-y2)
def dot(x,y,c,r=2):
    p.setFillColor(HexColor(c));p.circle(x,H-y,r,stroke=0,fill=1)
def box(x,y,w,h,c):
    p.setFillColor(HexColor(c));p.rect(x,H-y-h,w,h,stroke=0,fill=1)
def end():p.showPage();p.save()
def axis(X,Y,xs,ys,xlabel,ylabel):
    txt(3,10,ylabel,8,ink,bold=True)
    for i in ys:
        line(X(xs[0]),Y(i),X(xs[-1]),Y(i),pale)
        txt(X(xs[0])-4,Y(i)+2,str(i),7.7,gray,'r')
    for i in xs:
        line(X(i),Y(ys[0]),X(i),Y(ys[0])+3,gray)
        txt(X(i),Y(ys[0])+12,str(i),7.5,gray,'c')
    line(X(xs[0]),Y(ys[0]),X(xs[-1]),Y(ys[0]),ink)
    txt(132,H-3,xlabel,8,ink,'c')
start('calendars',121)
txt(2,9,'Send and receive reservations for two transfers',8.1,ink,bold=True)
X=lambda t:53+t*11.8
for j,t in enumerate(['Sender A','Sender B','Receiver']):
    y=20+20*j
    txt(47,y+9,t,8,gray,'r')
    box(53,y,16*11.8,12,'#F1F4F6')
    if j!=1:box(X(8),y,X(12)-X(8),12,blue);txt(X(10),y+8.9,'Booked',7.6,'#ffffff','c')
    if j!=0:
        box(X(2),y,X(6)-X(2),12,teal);txt(X(4),y+8.9,'Insert',7.6,'#ffffff','c')
        for h in [y,y+12]:line(X(12),h,X(16),h,red,.85,[2,1])
        for x in [12,16]:line(X(x),y,X(x),y+12,red,.85)
        txt(X(14),y+8.9,'Append',7.6,red,'c')
for x in [0,2,6,8,12,16]:
    txt(X(x),85,str(x),7.8,ink,'c')
txt(2,102,'Both policies preserve the existing booking at [8, 12).',8,ink)
txt(2,114,'The new transfer ends at 6 with insertion or 16 with append.',8,ink)
end()
names=dict(shared='Shared',swift='Swift',lite='Lite',core='Z-LPT',upward='H-rank',bound='Bound',raw='Swift-raw',heft='HEFT',edfeft='EDF-EFT',hecache='He',zhucache='Zhu',amadeo='Amadeo',edf='EDF',zhu='Z-short')
def label(k):
    a,_,b=k.partition('_')
    return names.get(a,a)+dict(native='',all='+',eft='-F',nocopy='-D',fast='-BG').get(b,'')
def table(file,caption,cols,rows):
    out=[r'\begin{table}[t]\centering\footnotesize\setlength{\tabcolsep}{3pt}',r'\caption{'+caption+'}',r'\begin{tabular}{@{}l'+'r'*(len(cols)-1)+r'@{}}\toprule',' & '.join(cols)+r'\\\midrule']
    for r in rows:out.append(' & '.join(r)+r'\\')
    out.append(r'\bottomrule\end{tabular}\end{table}')
    Path(file+'.tex').write_text('\n'.join(out)+'\n')
def vals(r,keys):return [('%.'+k[-1]+'f')%float(r[k[:-1]]) for k in keys.split()]
sim={r['arm']:r for r in read(T/'sim.csv')}
order='heft edfeft hecache_native zhucache_native amadeo_native hecache_eft zhucache_eft amadeo_eft hecache_all zhucache_all amadeo_all lite shared swift swift_nocopy swift_fast'.split()
table('tabmain','Calendar study. Rates in percent, work in MC, traffic in kB per arrival and decision P99 in microseconds per batch.', ['Policy','Timely','Reject','Late','Work','kB','P99'],[[label(k)]+vals(sim[k],'on2 reject2 late2 cpu0 kb0 p990') for k in order])
a=read(T/'sensitivity.csv')
order2='heft hecache_all zhucache_all amadeo_all lite shared swift'.split()
table('tabsens','Burst delivery by query work (1, 5, 25 MC) at 60\\% sharing and by sharing probability at 5 MC.', ['Policy','1 MC','5 MC','25 MC','0\\%','95\\%'],[[label(k)]+['%.2f'%float(next(x['on'] for x in a if x['arm']==k and int(x['share'])==h and int(x['mc'])==m)) for h,m in [(60,1),(60,5),(60,25),(0,5),(95,5)]] for k in order2])
for tag in ['local','bound','cheap','remote','sustain']:
    if not (T/(tag+'.csv')).exists():continue
    rows=read(T/(tag+'.csv'))
    if tag in ['remote','sustain']:
        rpc={x['arm']:x for x in read(T/(tag+'_rpc.csv'))}
        table('tab'+tag,('Short' if tag=='remote' else 'Continuous')+' hybrid execution. Plan in microseconds per batch, remote share of opened blocks and mean RPC in ms.', ['Policy','Timely','Reject','Plan','Calls','Share','RPC'],[[label(r['arm'])]+vals(r,'on2 reject2 plan_us0')+vals(rpc[r['arm']],'rpcs0 remote_pct2 mean_ms1') for r in rows])
    else:
        ni={x['arm']:x for x in read(T/(tag+'_ni.csv'))}
        table('tab'+tag,dict(local='Primary',bound='Follow-up',cheap='One CRC pass')[tag]+r' local panel. Rates in percent, plan in $\mu$s/batch, CPU in ms/job and one-sided lower difference in points.', ['Policy','Timely','Reject','Late','Plan','CPU','Lower'],[[label(r['arm'])]+vals(r,'on2 reject2 late2 plan_us0 cpu2')+(['---'] if r['arm']=='shared' else vals(ni[r['arm']],'lower2')) for r in rows])
table('tabci','Firefox projection. Four workers, 64 entries. Day-mean delivery, response time and daily P95 in hours.', ['Order','Timely','Mean','P95'],[[label(x['method'])]+vals(x,'on2')+['%.2f'%(float(x[k])/3600) for k in ['seconds','p95']] for x in read(T/'ci.csv') if x['workers']=='4' and x['slots']=='64'])
table('tabsteps','Cumulative enhancements, deadline delivery (percent). The last row switches to the older common framework.', ['Step','He','Zhu','Amadeo'],[[name]+['%.2f'%float(sim[k+'_'+key]['on']) for k in ['hecache','zhucache','amadeo']] for key,name in [('native','Adapted'),('adm','Admission'),('reuse','Pending reuse'),('dup','Duplication'),('fallback','Fallback'),('all','Legacy framework')]])
start('checks',134)
txt(4,10,'Timely delivery in burst conditions (%)',8,ink,bold=True)
for y in [65,70,75,80,85,90]:
    yy=110-3.2*(y-65);txt(18,yy+2,str(y),7,gray,'r');line(23,yy,232,yy,pale)
for i,c in enumerate([1,5,25]):txt(33+94*i,124,str(c)+' MC',8,ink,'c')
for i,(arm,col) in enumerate([('swift',teal),('shared',ink),('hecache_all',blue),('zhucache_all',red),('amadeo_all',orange)]):
    xx=4+i*49
    txt(xx,22,label(arm),7.4,col,bold=True)
    pts=[(33+94*j,110-3.2*(float(next(x['on'] for x in a if x['arm']==arm and int(x['share'])==60 and int(x['mc'])==m))-65)) for j,m in enumerate([1,5,25])]
    for u,v in zip(pts,pts[1:]):line(*u,*v,col,1.1,[2,2] if i%2 else [])
    for v in pts:dot(*v,col,1.9)
end()
start('rpcs',125)
txt(3,10,'Remote share of executed blocks (%)',8,ink,bold=True)
for i,r in enumerate(read(T/'sustain_rpc.csv')):
    y=19+i*21
    txt(51,y+9,label(r['arm']),7.8,ink,'r')
    box(56,y,40*float(r['remote_pct']),12,teal if r['arm']=='swift' else gray)
    txt(60+40*float(r['remote_pct']),y+9,'%.2f'%float(r['remote_pct']),8,ink)
end()
start('ci',141)
txt(3,10,'Daily timely delivery (%) at four workers, 64 entries',8,ink,bold=True)
daily=read(Path('../results/fire_days.csv'))+read(Path('../results/fire_days_dec.csv'))
for i,(k,col) in enumerate([('swift',teal),('shared',red),('heft',blue),('zhu',orange)]):
    txt(26+i*55,23,label(k),7.8,col,bold=True)
    z=[100*int(r['on_time'])/int(r['n']) for r in daily if r['method']==k and r['workers']=='4' and r['slots']=='64']
    lo=0
    if i==0:
        for val in (0,25,50,75,100):
            y=120-val*.85;txt(22,y+2,str(val),7,gray,'r');line(26,y,240,y,pale)
    for j,v in enumerate(z):dot(29+5.2*j,120-v*.85,col,1.4)
txt(77,135,'November',8,ink,'c');txt(185,135,'December',8,ink,'c')
line(135,32,135,121,gray,.5,[2,2])
end()
for tag,desc in [('local','Local primary'),('sustain','Continuous hybrid')]:
    table('tabcost'+tag,desc+r' panel. Controller and planning P95 in $\mu$s per batch (controller is a mean), logical kB per arrival, cache hit percentage and P95 latency of admitted jobs in ms.', ['Policy','Ctrl','Plan95','kB','Hit','P95'],[[label(r['arm'])]+vals(r,'controller_us0 p95_plan_us0 network_kb1 hit_pct1 p95_ms1') for r in read(T/(tag+'.csv'))])
