"""Validate an entire matched panel before exporting its public summaries.

The source of pairwise differences is the private little-endian outcome vector,
one word per scored task in input order. Resource checks use the full replay.
"""
import argparse
from collections import Counter
import csv
import gzip
import io
import json
import math
from pathlib import Path

import numpy as np

PAIRS = 'seed env new reference n rescued harmed net'.split()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def comparisons(raw, methods, counts, n):
    """Return each unordered comparison once, later method against earlier."""
    check(1 < len(methods) <= 16 and len(set(methods)) == len(methods), 'methods')
    check(n > 0 and len(raw) == 2*n, 'outcome file size')
    words = np.frombuffer(raw, dtype='<u2')
    check(int(words.max()) < 1 << len(methods), 'stray outcome bit')
    bits = [(words & (1 << i)) != 0 for i in range(len(methods))]
    for name, mask in zip(methods, bits):
        check(int(mask.sum()) == counts[name], f'on_time mismatch for {name}')
    pairs = []
    for i, a in enumerate(methods):
        for j, b in enumerate(methods[:i]):
            rescued = int(np.count_nonzero(bits[i] & ~bits[j]))
            harmed = int(np.count_nonzero(~bits[i] & bits[j]))
            net = counts[a] - counts[b]
            check(net == rescued - harmed, f'net difference for {a} and {b}')
            pairs.append((a, b, n, rescued, harmed, net))
    return pairs


def encode(columns, rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(columns)
    writer.writerows(rows)
    out = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=out, mtime=0) as z:
        z.write(stream.getvalue().encode('utf-8'))
    return out.getvalue()


SCORES = ('seed env method hash n on_time mean_ms p95_ms p99_ms requests blocks ind_mc '
          'base_mc extra_mc pre_mc queries lookup_mc hits joins fg_kb bg_kb fg_us bg_us '
          'writes_kb peak_kb peak_us direct_us he_am he_steps he_moves he_unstable '
          'pre_count dp_calls dp_scaled offsite us_job').split()
FLOAT = {'mean_ms', 'p95_ms', 'p99_ms', 'us_job'}
TOTAL = [k for k in SCORES if k not in FLOAT | {'seed', 'env', 'method', 'hash', 'peak_kb', 'peak_us'}]
SIGNATURE = ['hash', 'n', 'requests', 'blocks', 'ind_mc']


def validate(raw, env, seed, n, mbps, cap):
    """Check conservation laws without rounding uint64 input fingerprints."""
    check(None not in raw and None not in raw.values(), 'malformed score row')
    r = {}
    for key, value in raw.items():
        if key not in ('env', 'method'):
            value = float(value) if key in FLOAT else int(value)
            check(value >= 0 and (key not in FLOAT or math.isfinite(value)), key)
        r[key] = value
    m = r['method']
    check(r['seed'] == seed and r['env'] == env, 'wrong input')
    check(r['hash'] < 2**64, 'input hash')
    check(r['n'] == n and 0 <= r['on_time'] <= n, 'scored tasks')
    check(r['requests']*24 == n*26, 'preheat count')
    check(r['p95_ms'] <= r['p99_ms'], 'tail order')
    for q in (95, 99):
        check((r[f'p{q}_ms']-.1)*(n-q*n//100) <= n*(r['mean_ms']+.001), f'P{q} vs mean')
    blocks = r['blocks']
    check(r['requests'] <= blocks <= 10*r['requests'], 'block count')
    check(200*blocks <= r['ind_mc'] <= 600*blocks, 'independent compute')
    check(r['base_mc'] + r['extra_mc'] <= r['ind_mc'], 'foreground compute')
    check(5*(r['pre_mc'] + r['extra_mc']) <= r['ind_mc'], 'extra compute budget')
    check(200*r['pre_count'] <= r['pre_mc'] <= 600*r['pre_count'], 'precompute count')
    check(r['hits'] <= r['queries'] <= blocks, 'paid queries')
    check(r['hits'] + r['joins'] <= blocks, 'reuse count')
    check(r['queries']*25 == r['lookup_mc'], 'lookup charge')
    check(r['dp_scaled'] <= r['dp_calls'], 'DP calls')
    check(r['peak_kb'] <= 3600, 'cache capacity')
    check(not cap or r['writes_kb'] <= 26*10*cap, 'write cap')
    check(r['peak_us'] <= r['direct_us'] <= r['bg_us'], 'direct wait accounting')
    check(r['peak_us'] <= (32*8000+mbps-1)//mbps, 'background service quantum')
    # Every scheduled transfer is an integer number of kB. Ceiling to whole
    # microseconds costs at most (mbps-1)/mbps us per nonempty reservation.
    for flow in ('fg', 'bg'):
        kb = r[flow+'_kb']
        delta = mbps*r[flow+'_us'] - 8000*kb
        check(0 <= delta <= (0 if 8000 % mbps == 0 else (mbps-1)*kb), flow+' link')
    if m in ('local', 'off', 'merge'):
        check(not (r['queries'] or r['writes_kb'] or r['bg_kb']), 'disabled cache')
    if m == 'local':
        check(r['fg_kb'] == r['joins'] == 0 and r['base_mc'] == r['ind_mc'], 'local service')
    if m in ('he', 'he_direct', 'zhu', 'zhu_nopre', 'zhu_early'):
        saved = r['ind_mc'] - r['base_mc']
        reused = r['hits'] + r['joins']
        check(r['extra_mc'] == 0 and 200*reused <= saved <= 600*reused, 'paper reuse accounting')
    check(r['fg_kb'] <= (520 if m == 'he' else 260)*blocks, 'forwarded result size')
    if m in ('he','he_direct'):
        check(r['writes_kb'] == r['bg_kb'] and r['joins'] == 0, 'He placement transfers')
    else:
        check(not any(r[k] for k in ('he_am', 'he_steps', 'he_moves', 'he_unstable')), 'He counters')
    if m in ('zhu', 'zhu_nopre','zhu_early'):
        check(r['bg_kb'] == 0 and r['pre_count']*140 <= r['writes_kb'], 'Zhu local refresh')
    else:
        check(r['dp_calls'] == 0, 'Zhu counters')
    if m not in ('zhu','zhu_early'):
        check(r['pre_count'] == 0, 'unexpected precomputation')
    return r


def audit(root, methods, spec):
    """Check the full Cartesian product, never skipping a difficult stream."""
    seeds = range(*spec['range'])
    axes = (spec['mbps'], spec['caps'])
    check(seeds and spec['requests'], 'empty protocol')
    check(all(x and len(set(x)) == len(x) for x in axes), 'bad protocol axis')
    check(min(axes[0]) > 0 and min(axes[1]) >= 0, 'bad rate or write budget')
    cases = {f'{load}_{b}_{c}': (load, n, b, c)
             for load, n in spec['requests'].items() for b in axes[0] for c in axes[1]}
    expected = {f'{e}_{s}' for e in cases for s in seeds}
    listed = {f.stem[len('scores_'):] for f in root.glob('scores_*.csv')}
    flags = {f.stem for f in (root / 'private').glob('*.u16')}
    check(listed == expected, 'wrong scores file set')
    check(flags == expected, 'wrong outcome file set')
    totals = {m: Counter() for m in methods}
    counts = Counter()
    signatures, controls = {}, {}
    repeats = 0
    scores, pairs = [], []
    for env, (load, n, mbps, cap) in sorted(cases.items()):
        for seed in seeds:
            stem = f'{env}_{seed}'
            with (root / f'scores_{stem}.csv').open(newline='') as stream:
                reader = csv.DictReader(stream)
                check(reader.fieldnames == SCORES, f'header for {stem}')
                rows = list(reader)
            check([r['method'] for r in rows] == methods, f'method order for {stem}')
            on = {}
            for row in rows:
                m = row['method']
                try:
                    r = validate(row, env, seed, n, mbps, cap)
                except (ValueError, TypeError) as err:
                    raise ValueError(f'{stem} {m}: {err}') from err
                sig = tuple(r[k] for k in SIGNATURE)
                ref = signatures.setdefault((load, seed), sig)
                check(sig == ref, f'unmatched inputs at {stem} {m}')
                on[m] = r['on_time']
                totals[m].update({k: r[k] for k in TOTAL})
                scores.append([row[k] for k in SCORES])
            raw = (root / 'private' / (stem+'.u16')).read_bytes()
            try:
                contrasts = comparisons(raw, methods, on, n)
            except ValueError as err:
                raise ValueError(f'{stem}: {err}') from err
            # No-cache controls cannot depend on write limits. Local service
            # cannot depend on bandwidth either. Match every flag and all
            # deterministic measurements, including latency and resource use.
            words = np.frombuffer(raw, dtype='<u2')
            for bit, row in enumerate(rows):
                m = row['method']
                if m not in ('local', 'off', 'merge'):
                    continue
                key = (load, seed, m, None if m == 'local' else mbps)
                mask = np.packbits((words & (1 << bit)) != 0).tobytes()
                metrics = tuple(row[k] for k in SCORES if k not in ('env', 'us_job'))
                if key in controls:
                    check(controls[key] == (mask, metrics), f'negative control {m} at {stem}')
                    repeats += 1
                else:
                    controls[key] = (mask, metrics)
            pairs.extend((seed, env, *p) for p in contrasts)
            counts.update(streams=1, requests=n, arms=len(methods), flags=n*len(methods),
                          mask_pairs=len(contrasts), paired_tasks=n*len(contrasts))
    for load in spec['requests']:
        check(len({signatures[load, s][0] for s in seeds}) == len(seeds), f'duplicate seeds for {load}')
    check(counts['streams'] == len(expected), 'stream coverage')
    check(counts['requests'] == sum(r[1] for r in cases.values())*len(seeds), 'task coverage')
    check(len(scores) == len(expected)*len(methods), 'method coverage')
    check(len(pairs) == len(expected)*math.comb(len(methods), 2), 'pair coverage')
    if 'he' in totals:
        check(totals['he']['he_steps'] > 0 and totals['he']['he_am'] > 0, 'inactive He solver')
    if 'zhu' in totals:
        check(totals['zhu']['dp_calls'] > 0, 'inactive Zhu solver')
    report = dict(stage=root.name, seeds=len(seeds), environments=len(cases), methods=methods,
                  totals_by_method=totals, matched_input_groups=len(signatures),
                  negative_control_repeats=repeats, **counts)
    return scores, pairs, report


def export(suite):
    protocol = json.loads(Path('protocol.json').read_text())
    spec = protocol['suites'][suite]
    scores, pairs, report = audit(Path('runs') / suite, protocol['methods'], spec)
    dest = Path('results')
    dest.mkdir(exist_ok=True)
    for label, header, rows in [('scores', SCORES, scores), ('pairs', PAIRS, pairs)]:
        (dest/f'{suite}_{label}.csv.gz').write_bytes(encode(header, rows))
    (dest/f'{suite}_audit.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'totals_by_method'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite')
    export(parser.parse_args().suite)
