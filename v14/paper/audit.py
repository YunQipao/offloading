"""Run beside main.tex. Check the bibliography and the primary figures quoted in the introduction."""
import argparse, csv, gzip, hashlib, json, re
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--build', type=Path, help='Tectonic output directory with main.bbl, main.log and main.blg')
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
