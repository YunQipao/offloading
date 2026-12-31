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
data=read('../results/statistics.csv')
def row(g,c,a,m):
    return rows[g,c,a,m]
rows={(x['group'],x['cell'],x['arm'],x['metric']):x for x in data}
names={'hecache':'He','amadeo':'Amadeo','zhucache':'Zhu','shared':'Shared','edfeft':'EDF-EFT','heft':'HEFT','swift':'Swift','lite':'Lite','direct':'Direct','adaptive':'AR'}
def label(a):
    k,_,s=a.partition('_')
    if k=='swift' and s:return {'first':'EDF only','full':'All five','fast':'No fills','nogate':'No gate','single':'Separate checks','nomerge':'No pending','nocopy':'No copy','off':'No cache'}[s]
    return names.get(k,k)+dict(native='',all='+',aligned='+C',eft='-F',fallback='-R').get(s,'')
def val(x):
    m=x['metric']
    digits=2 if m in ['on','reject'] else 1
    sig='*' if x['p_holm'] and float(x['p_holm'])<.05 else ''
    return ('$%.*f\\pm%.*f'%(digits,float(x['mean']),digits,float(x['sd'])))+'$'+sig
def table(name,cap,header,body):
    s=[r'\begin{table*}[t]\centering\caption{'+cap+r'}\footnotesize\setlength{\tabcolsep}{2.5pt}',r'\resizebox{\textwidth}{!}{\begin{tabular}{@{}l'+'r'*(len(header)-1)+r'@{}}\toprule',' & '.join(header)+r'\\\midrule']
    s+=[' & '.join(r)+r'\\' for r in body]
    s+=[r'\bottomrule\end{tabular}}\end{table*}']
    Path(name+'.tex').write_text('\n'.join(s)+'\n')
main='heft edfeft hecache_native zhucache_native amadeo_native hecache_eft zhucache_eft amadeo_eft hecache_fallback zhucache_fallback amadeo_fallback hecache_all hecache_aligned zhucache_all amadeo_all lite shared adaptive swift'.split()
abl='swift_off swift_nogate swift_nomerge swift_nocopy swift_single swift_first swift_full swift_fast swift'.split()
for g,arms in [('main',main),('ablation',abl)]:
    table('tab'+g,('Policy comparison' if g=='main' else 'Swift ablations')+r'. Mean $\pm$ sample SD over 30 seeds. A star marks a Holm-adjusted difference from Swift at 0.05. Work, traffic and CPU are per arrival. P99 and planning time are per nonempty batch.', ['Policy','Timely (\\%)','Reject (\\%)','Work (MC)','Traffic (kB)','P99 ($\\mu$s)','Plan ($\\mu$s)','CPU (ms)'],[[label(k)]+[val(row(g,'all',k,m)) for m in 'on reject work traffic p99 plan cpu'.split()] for k in arms])
table('tabsteps',r'Delivery in percent. Stars compare each variant to its corresponding adaptation. R and F differ in admission and reuse. The last column changes the cache framework.', ['Source','Adapted','F only','Admission','Pending','Copy','R (reroute)','Legacy +'],[[label(k)]+[val(row('enhancement',k,k+'_'+s,'on')) for s in 'native eft adm reuse dup fallback all'.split()] for k in ['hecache','zhucache','amadeo']])
arms='hecache_aligned zhucache_all amadeo_all shared swift'.split()
levels='bw=10 bw=25 bw=100 rate=2 rate=6 rate=0 rate=-4 mc=1 mc=5 mc=25 share=0 share=60 share=95'.split()
table('tabsens',r'Delivery sensitivity in percent. Stars compare with Swift at the same level. Bandwidth and load use 30 seeds. Query cost and share use twelve paired burst seeds.', ['Setting']+[label(a) for a in arms],[[v]+[val(row('sensitivity',k,a,'on')) for a in arms] for k,v in zip(levels,['10 Mb/s','25 Mb/s','100 Mb/s','Two','Six','Mixed','Burst','1 MC','5 MC','25 MC','Zero share','60\\% share','95\\% share'])])
cost={x['arm']:x for x in read('../results/cost.csv')}
for name,keys,scale,title in [('wire',['up','down','bg'],.154,'Traffic per arrival (kB)'),('work',['base','extra','lookup'],.074,'Processor work per arrival (MC)')]:
    start(name,133)
    txt(2,10,title,8,ink,bold=True)
    for j,k in enumerate(keys):
        box(5+80*j,18,8,7,[blue,teal,orange][j])
        txt(16+80*j,24,dict(up='Input',down='Output',bg='Refresh',base='Primary',extra='Copy',lookup='Check')[k],7.5)
    for i,a in enumerate(arms):
        y=33+20*i
        txt(47,y+8,label(a),7.7,ink,'r')
        x=51;total=0
        for j,k in enumerate(keys):
            v=float(cost[a][k]);total+=v
            box(x,y,v*scale,10,[blue,teal,orange][j]);x+=v*scale
        txt(x+3,y+8,'%.1f'%total,7.5,ink)
    end()
