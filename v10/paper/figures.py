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
T=Path('../../v9/results/tables')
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
start('contrast',163)
rows=read(T/'cell_diff.csv')
X=lambda t:48+(t+.25)*67
for v in [0,1,2]:
    line(X(v),20,X(v),142,gray if not v else pale)
    txt(X(v),151,str(v),8,gray,'c')
txt(1,9,'AR minus direct (percentage points)',8.5,ink,bold=True)
for i,(b,col) in enumerate([(10,red),(25,teal),(100,blue)]):
    for j,(r,name) in enumerate([(2,'Light'),(6,'Heavy'),(0,'Burst'),(-4,'Batch')]):
        a=next(q for q in rows if int(q['rate'])==r and int(q['bw'])==b and q['method']=='adaptive')
        y=29+31*j+6*i
        if i==1:txt(2,y+2,name,8)
        l,h,v=[float(a[x]) for x in ['on_lo','on_hi','on']]
        line(X(l),y,X(h),y,col,1.2)
        dot(X(v),y,col,2.15)
for i,(b,col) in enumerate([(10,red),(25,teal),(100,blue)]):
    x=63+i*62;dot(x,159,col);txt(x+6,161,str(b)+' Mbps',7.6,col)
end()
start('frontier',166)
X=lambda t:30+(t-10)*8.3
Y=lambda v:139-(v-94.4)*135
axis(X,Y,[10,15,20,25,30,35],[94.4,94.6,94.8,95.0,95.2],'Planning time per offered job (microseconds)','On-time delivery (%)')
labels={'direct':('Direct',6,2),'quick':('Quick',5,4),'adaptive':('AR',-18,4),'joint':('Joint',-20,-4),
    'cascade':('Cascade',-17,-6),'rich':('Rich',-8,-6),'pair':('Pair',4,-6),'localfit':('Local fit',-15,12),'fit2':('Fit-2',6,4)}
for r in read(T/'second_means.csv'):
    label,dx,dy=labels[r['arm']];x=X(float(r['us']));y=Y(float(r['on']))
    col=teal if r['arm'] in ('pair','rich','cascade') else red if r['arm'] in ('direct','quick') else blue
    dot(x,y,col,2.5);txt(x+dx,y+dy,label,7.8,col,bold=True)
end()
start('training',165)
X=lambda t:24+t*.210
Y=lambda v:136-(v+10)*20
axis(X,Y,[0,256,512,768,1024],[-10,-9,-8,-7,-6,-5],'Training block','Validation utility per job')
for h,(seed,col,dash) in enumerate([(50101,blue,[3,1]),(50103,red,[1,1]),(50102,teal,[])]):
    a=json.loads(Path('../../v9/dgma/results/training/'+str(seed)+'.json').read_text())['validation']
    pts=[(X(r['block']),Y(r['raw_utility'])) for r in a]
    for u,v in zip(pts,pts[1:]):line(*u,*v,col,.9,dash)
    for xy in pts:dot(*xy,col,.85)
    x=35+52*h;line(x,19,x+14,19,col,1,dash);txt(x+17,21,str(seed),7,col)
dot(X(864),Y(-4.9275),teal,2.5)
end()
start('measured',175)
X=lambda t:154+t*7.4
txt(1,9,'Change in measured on-time delivery (pp)',8.4,ink,bold=True)
for v in [-5,0,5,10]:
    line(X(v),19,X(v),159,gray if not v else pale)
    txt(X(v),171,str(v),7.8,gray,'c')
for folder,head,y0,col,labels in [
        ('results','Admission enabled vs. compulsory service',22,teal,
         [('Direct','direct_gate_minus_keep'),('AR','adaptive_gate_minus_keep')]),
        ('results','Search vs. direct with admission',65,blue,
         [('AR','gate_adaptive_minus_direct'),('Quick (new seeds)','quick_minus_direct'),('Pair (new seeds)','pair_minus_direct')]),
        ('sensitivity','Scaled vs. original estimate',117,red,
         [('Direct','direct_x17_minus_original'),('Quick','quick_x17_minus_original'),('AR','adaptive_x17_minus_original')])]:
    box(0,y0-8,W,11,'#EFF4F7')
    txt(2,y0,head,7.6,ink,bold=True)
    for i,(label,key) in enumerate(labels):
        path='extension' if 'new seeds' in label else folder
        row=next(r for r in read(Path('../../v9/live')/path/'paired.csv') if r['mbps']=='0' and r['contrast']==key)
        y=y0+13+12*i
        txt(4,y+2,label,7.7,col)
        l,m,h=(X(float(row[k])) for k in ('on_pct_lo','on_pct','on_pct_hi'))
        line(l,y,h,y,col,1.1)
        dot(m,y,col,2.3)
end()
start('soak',151)
X=lambda t:24+t*3.54
Y=lambda t:121-(t-50)*4.65
axis(X,Y,[0,10,20,30,40,50,60],[50,55,60,65,70],'Elapsed time (seconds)','On-time delivery (%)')
line(X(30),Y(70),X(30),Y(50),gray,1,[2,2])
txt(X(30)+3,119,'Hot set changes',7,gray)
data=read(Path('../../v9/live/soak/windows.csv'))
for i,(key,title,c,dash) in enumerate([('direct','Direct',blue,[]),('quick','Quick',teal,[1.5,1.5]),('adaptive','AR',red,[4,1.5])]):
    a=[(X(float(r['window_s'])+2.5),Y(float(r['on_pct']))) for r in data if r['arm']==key]
    for u,v in zip(a,a[1:]):line(*u,*v,c,1,dash)
    for xy in a:dot(*xy,c,1.55)
    x=36+i*70
    line(x,18,x+15,18,c,1.2,dash);txt(x+19,20.5,title,7.6,c)
end()
T=Path('../results/tables')
start('queue',183)
txt(2,9,'Change in on-time delivery (percentage points)',8.1,ink,bold=True)
spec=[
    ('direct','cold','Online vs. cold'),
    ('guard','direct','Guard vs. direct'),
    ('bounded','direct','3 vs. 40 ms wait'),
    ('priority','direct','Queries first'),
    ('shortlist','priority','Guard, queries first')]
X=lambda t:120+t*3.5
for t in [-10,0,10,20,30]:
    line(X(t),35,X(t),163,gray if t==0 else pale)
    txt(X(t),176,str(t),7.6,gray,'c')
for i,(a,b,label) in enumerate(spec):
    y=45+i*26
    txt(2,y+5,label,7.4)
    for j,key in enumerate((['priority','remote_priority'] if i>=3 else ['measured','multi'])):
        q=next(r for r in read(T/(key+'_pairs.csv')) if r['arm']==a and r['ref']==b)
        lo,m,hi=[X(float(q[f])) for f in ['on_lo','on','on_hi']]
        c=[teal,red][j];h=y+j*7
        line(lo,h,hi,h,c,1.1);dot(m,h,c,2.2)
line(0,110,246,110,pale,.8,[2,2])
for i,label in enumerate(['Ten local workers','Three local, one remote']):
    x=[6,117][i];c=[teal,red][i]
    dot(x,24,c);txt(x+6,26,label,7.6,c)
end()
