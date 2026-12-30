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
from statistics import mean
start('flow',146)
for y,t in [(4,'Two applications, five references, three distinct keys'),(63,'One nominal plan, at most two additional trials')]:
    txt(4,y+6,t,7.7,ink,bold=True)
for i,(label,keys) in enumerate([('Job 1','ABC'),('Job 2','AC')]):
    y=17+19*i
    txt(5,y+10,label,8,gray)
    for j,k in enumerate(keys):
        x=39+19*j;col={'A':teal,'B':blue,'C':red}[k]
        box(x,y,16,14,col);txt(x+8,y+10,k,8,'#FFFFFF','c',True)
    line(99,y+7,113,34,gray,1)
line(113,34,126,34,gray,1)
for j,k in enumerate('ABC'):
    col={'A':teal,'B':blue,'C':red}[k]
    x=132+j*19
    box(x,27,16,14,col);txt(x+8,37,k,8,'#FFFFFF','c',True)
txt(192,31,'Paid read',8,ink,bold=True)
txt(192,42,'per key',8,gray)
for i,(label,line2) in enumerate([('1   EDF','All arrivals'),('2   Residual','If incomplete'),('3   Slack','If route fails')]):
    x=4+84*i
    box(x,77,72,29,'#E6EFF2')
    txt(x+36,88,label,8,ink,'c',True)
    txt(x+36,100,line2,7.3,gray,'c')
    if i<2:
        line(x+73,91,x+82,91,blue,1)
        for yy in [88,94]:line(x+79,yy,x+82,91,blue,1)
box(4,113,240,30,ink)
txt(124,125,'Keep the larger admitted set by count.',8,'#FFFFFF','c',True)
txt(124,136,'Use live risk only for identical membership.',7.5,'#FFFFFF','c')
end()

def panel(tag):return {r['arm']:r for r in read(T/(tag+'.csv'))}
start('windows',149)
a=read(T/'windows.csv')
X=lambda t:23+t*3.62
Y=lambda v:120-3.4*(v-30)
axis(X,Y,[0,15,30,45,60],[30,35,40,45,50,55],'Time since first arrival (s)','Timely jobs (%)')
for ix,(arm,name,col,dash) in enumerate([('direct','Direct',gray,[3,2]),('shared','Shared',red,[1,2]),('lite','Lite',teal,None)]):
    x=98+ix*51
    line(x,7,x+11,7,col,1.4,dash);txt(x+14,10,name,7.6,col)
    z=[(X(i+2.5),Y(mean(float(t['on_pct']) for t in a if t['arm']==arm and int(t['window_s'])==i))) for i in range(0,60,5)]
    for u,v in zip(z,z[1:]):line(*u,*v,col,1.35,dash)
    for v in z:dot(*v,col,1.65)
end()
if (T/'local.csv').exists():
    start('loss',158)
    t=panel('local')
    for i,(key,col,name) in enumerate([('on',teal,'Timely'),('late',orange,'Late'),('reject',gray,'Rejected')]):
        x=40+64*i
        box(x,4,9,7,col);txt(x+12,11,name,7.8,ink)
    for row,(key,name) in enumerate([('old','AR'),('online','Online'),('direct','Direct'),('shared','Shared'),('one','EDF'),('lite','Lite'),('fifo','FIFO')]):
        y=21+18*row;x=41
        txt(37,y+9,name,7.6,ink,'r',key=='lite')
        for k,col in [('on',teal),('late',orange),('reject',gray)]:
            w=float(t[key][k])*1.72;box(x,y,w,12,col);x+=w
        txt(247,y+9,'%.1f%%'%float(t[key]['on']),7.6,ink,'r',key=='lite')
    for v in [0,25,50,75,100]:txt(41+v*1.72,154,str(v),7,gray,'c')
    end()
if (T/'sim.csv').exists():
    start('grid',140)
    data=read(T/'sim_cells_pairs.csv')
    txt(3,9,'Lite minus Direct (percentage points)',8,ink,bold=True)
    for col,bw in enumerate([10,25,100]):
        x=86+54*col;txt(x+25,26,str(bw)+' Mb/s',7.4,gray,'c')
        for row,(rate,label) in enumerate([(2,'Light'),(6,'Sustained'),(0,'Periodic'),(-4,'Burst')]):
            d=next(x for x in data if x['arm']=='lite' and x['ref']=='direct' and int(x['rate'])==rate and int(x['bw'])==bw)
            diff=float(d['on']);y=33+26*row
            if not col:txt(4,y+14,label,8,ink)
            shade='#EBF0F2' if abs(diff)<.005 else ('#C7E7DC' if diff>0 else '#F8DCCB')
            box(x,y,51,23,shade)
            txt(x+25,y+15,'0.00' if abs(diff)<.005 else '%+.2f'%diff,8.5,ink,'c',True)
    end()
    start('cost',143)
    txt(3,10,'Mean planning time per batch (microseconds)',8,ink,bold=True)
    for j,(tag,label) in enumerate([('local','Local'),('remote','Hybrid'),('long','Long')]):
        t=panel(tag)
        y=22+j*40
        txt(4,y+17,label,7.6,ink,bold=True)
        for i,(a,col,n) in enumerate([('direct',blue,'Direct'),('shared',gray,'Shared'),('lite',teal,'Lite')]):
            v=float(t[a]['plan_us']);width=v*.36
            txt(68,y+11*i+7,n,7,gray,'r')
            box(72,y+11*i,width,8,col)
            txt(76+width,y+11*i+7,str(round(v)),7.6,ink)
    end()
