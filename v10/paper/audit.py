"""Run beside main.tex. Check the bibliography and the primary figures quoted in the introduction."""
import argparse, csv, gzip, hashlib, json, re
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--build', type=Path, help='Tectonic output directory with main.bbl, main.log and main.blg')
parser.add_argument('--scores', action='store_true', help='check the quoted simulation results in ../results/')
args = parser.parse_args()
sources = '\n'.join(f.read_text() for f in sorted(root.rglob('*.tex')))
sources = re.sub(r'(?<!\\)%[^\n]*', '', sources)
bib = (root / 'refs.bib').read_text()
keys = re.findall(r'^@\w+\s*\{\s*([^,\s]+),', bib, re.M)
cites = {k.strip() for group in re.findall(r'\\cite(?:\[[^\]]*\])?\{([^}]+)\}', sources)
         for k in group.split(',')}
dois = re.findall(r'^\s*doi\s*=\s*\{([^}]+)\}', bib, re.I | re.M)
assert len(keys) == len(set(keys)), 'duplicate BibTeX key'
assert len(dois) == len(set(d.lower() for d in dois)), 'duplicate DOI'
assert all(re.fullmatch(r'10\.\d{4,9}/\S+', d) for d in dois)
assert cites and cites <= set(keys), sorted(cites - set(keys))
print(f'{len(cites)} keys cited, {len(keys)} bibliography entries, {len(dois)} unique DOI fields')
if set(keys) - cites:
    print('Uncited entries:', sorted(set(keys)-cites))
if args.build:
    p = args.build
    log = (p/'main.log').read_text()
    bbl = (p/'main.bbl').read_text()
    blg = (p/'main.blg').read_text()
    rendered = set(re.findall(r'\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}', bbl))
    assert rendered >= cites, sorted(cites-rendered)
    trouble = [t for t in log.splitlines() if re.search(
        r'undefined references|undefined citations|Warning: .*undefined|Missing character:|multiply defined|Overfull \\[hv]box', t, re.I)]
    trouble.extend(s for s in blg.splitlines() if s.startswith('Warning--'))
    assert not trouble, trouble
    print('All references resolved. No detected overflow or missing glyph.')
if args.scores:
    p = root.parent.parent/'v9/results'
    f = p/'main.csv.gz'
    assert hashlib.sha256(f.read_bytes()).hexdigest() == json.loads((p/'main.json').read_text())['sha256']
    with gzip.open(f, 'rt') as stream:
        d = {(r['arm'],r['seed'],r['bw'],r['rate']):r for r in csv.DictReader(stream)
             if r['arm'] in ('direct','adaptive') and r['lag']=='0'}
    a = [r for key,r in d.items() if key[0]=='adaptive']
    b = [d['direct',r['seed'],r['bw'],r['rate']] for r in a]
    assert len(a) == len(b) == 30*12
    assert all(x['hash']==y['hash'] and x['n']==y['n'] for x,y in zip(a,b))
    def rate(rows,bw=None):
        return mean(100*int(r['good'])/int(r['n']) for r in rows if not bw or int(r['bw'])==bw)
    def planning(rows):
        return mean(int(r['plan_ns']) / int(r['all']) for r in rows)
    values = [rate(b),rate(a),rate(a)-rate(b),rate(a,10)-rate(b,10),rate(a,100)-rate(b,100)]
    printed = [f'{v:.3f}' for v in values]+[f'{planning(a)/planning(b):.2f}']
    text = (root/'introduction.tex').read_text()
    assert all(v in text for v in printed), printed
    print('Direct %, AR %, change in points, changes at 10 and 100 Mbps, time ratio:', *printed)
    def rows(path):
        with path.open() as f:
            return list(csv.DictReader(f))
    def table(filename,label):
        latex=(root/filename).read_text().split(r'\label{tab:'+label+'}')[1]
        latex=latex.split(r'\midrule')[1].split(r'\bottomrule')[0]
        out={}
        for line in latex.strip().splitlines():
            name,*nums=re.sub(r'\\textbf\{([^}]+)\}',r'\1',line.rstrip().rstrip('\\')).split('&')
            out[name.strip()]=[x.strip() for x in nums]
        return out
    for label,src,fields,places,names in [
        ('main',p/'tables/main_means.csv',['on','mc','kb','us'],[3,0,0,2],
         ['lpt','moore','spt','lax','edf0','edf','none','direct','group','port','all','adaptive','fit2','joint']),
        ('live',root.parent.parent/'v9/live/results/macro.csv',['on_pct','reject_pct','plan_us'],[2,2,2],
         ['none','direct','group','port','adaptive'])]:
        printed=table('evaluation.tex' if label=='main' else 'runtime.tex',label)
        assert len(printed)==len(names)
        data=rows(src)
        for (key,nums),arm in zip(printed.items(),names):
            subset=sorted([d for d in data if d['arm']==arm],key=lambda r:r.get('gate',0))
            want=[format(float(subset[-1][field]),'.'+str(digits)+'f') for field,digits in zip(fields,places)]
            if label=='live':want.insert(0,format(float(subset[0]['on_pct']),'.2f'))
            assert nums==want,(key,nums,want)
    print("PASS simulation and continuous-execution tables")
    # Published v10 tables must agree with the independently derived summaries.
    base=root.parent/'results'/'tables'
    for label,src,names,cols in [
        ('matched','sim','he hecache zhu zhucache amadeo edf none direct guard adaptive',
         [('on',3),('mc',0),('kb',0),('us',2)]),
        ('follow','measured','cold fixed pooled direct ar guard bounded budget',
         [('on',2),('reject_pct',2),('plan_us',0)])]:
        data={r['arm']:r for r in rows(base/(src+'.csv'))}
        table_rows=table('findings.tex',label)
        assert len(table_rows)==len(names.split())
        for arm,printed in zip(names.split(),table_rows.values()):
            want=[format(float(data[arm][name]),'.'+str(prec)+'f') for name,prec in cols]
            assert printed==want,(arm,printed,want)
    print('PASS follow-up tables')
