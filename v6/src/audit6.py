"""Recount private task outcomes before publishing the v6 aggregate panels.

The iteration-by-iteration copy budget including preheat is asserted in C++.
Here we additionally test the observed aggregate on the scored suffix, for
which every bit is retained. Elapsed times cannot be reconstructed from bits.
"""
from collections import Counter
from pathlib import Path
import argparse
import csv
import json
import math
import numpy as np


GUARD = 'merge old open new first fixed cpu post search v6'.split()
JOINT = 'off slow_fifo slow rank_fifo rank lru fast fixed dual_fifo dual open cpu joint first merge budget'.split()
SIZES = {'g_batch': 5760, 'g_stream': 5760, 'g_burst': 4680, 'g_dense': 7056}
BANDS = (5, 10, 25)
JOINT_BANDS = (*BANDS, 100)
SCORES = ('seed env method hash n on_time mean_ms p95_ms blocks ind_mc base_mc '
          'extra_mc lookup_mc queries hits joins copies offers accepted tx_kb '
          'write_kb U epochs tests us_job').split()
PAIRS = 'seed env new reference n rescued harmed net'.split()
SIGNATURE = 'hash n blocks ind_mc'.split()
TOTAL = 'n on_time blocks ind_mc base_mc extra_mc lookup_mc queries hits joins copies offers accepted tx_kb write_kb epochs tests'.split()


def rows(path, fields, env, seed):
    with path.open(newline='') as stream:
        data = csv.DictReader(stream)
        assert data.fieldnames == fields, path
        for r in data:
            assert None not in r and None not in r.values()
            assert int(r['seed']) == seed and r['env'] == env
            for k in r:
                if k in ('env', 'method', 'new', 'reference'):
                    continue
                if k in ('mean_ms', 'p95_ms', 'U', 'us_job'):
                    r[k] = float(r[k])
                    assert math.isfinite(r[k])
                else:
                    r[k] = int(r[k])
                assert r[k] >= 0 or k == 'net'
            yield r


def guard_cases():
    cases = {f'{e}_{b}': n for e, n in SIZES.items() for b in BANDS}
    cases.update(g_conflict=840, g_clear=840)
    return cases


def joint_cases():
    return {f'j_{e[2:]}_{b}': n for e, n in SIZES.items() for b in JOINT_BANDS}


def joint_checks(name, r):
    if name == 'merge':
        assert r['copies'] == r['offers'] == 0
    assert 6*r['n'] <= r['blocks'] <= 10*r['n']
    assert 200*r['blocks'] <= r['ind_mc'] <= 600*r['blocks']
    assert 200*r['copies'] <= r['extra_mc'] <= 600*r['copies']
    slow = r['U']*3600
    assert abs(round(slow)-slow) < 1e-5 and round(slow) <= r['write_kb']
    if name in ('off', 'lru', 'fast'):
        assert r['U'] == 0
    if name == 'off':
        assert r['write_kb'] == r['hits'] == 0
    if name in ('slow_fifo', 'slow', 'rank_fifo', 'rank'):
        assert round(slow) == r['write_kb']


def guard_checks(env, name, r, marks):
    assert r['queries'] == r['write_kb'] == r['U'] == 0
    if name == 'merge':
        assert r['copies'] == r['offers'] == 0
    if name in ('search', 'open'):
        assert r['offers'] == r['accepted']
    if name in ('search', 'v6'):
        assert r['tests'] <= 36 * r['epochs']
    if env in ('g_conflict', 'g_clear'):
        allow = name in ('old', 'open', 'search')
        urgent = not allow or env == 'g_clear'
        # Exact replay order for every repetition, not just matching totals.
        expected = [True, True, True, True, allow, urgent, urgent]
        assert np.all(marks.reshape(120, 7) == expected)
        assert r['blocks'] == r['n'] and r['epochs'] == 360
        assert r['ind_mc'] == 264000 and r['base_mc'] == 216000
        assert r['copies'] == r['accepted'] == (120 if allow else 0)
        assert r['offers'] == (0 if name == 'merge' else 120)
        assert r['extra_mc'] == 400*r['copies']
        assert r['tx_kb'] == 200*r['joins'] == (0 if allow else 24000)
    else:
        assert 6*r['n'] <= r['blocks'] <= 10*r['n']
        assert 200*r['blocks'] <= r['ind_mc'] <= 600*r['blocks']
        assert 200*r['copies'] <= r['extra_mc'] <= 600*r['copies']
        assert r['tx_kb'] <= 260*r['blocks']
        assert r['epochs'] <= (288 if env.startswith('g_batch_') else 2880)


def aggregate(r, n):
    assert 0 < n == r['n'] and r['on_time'] <= n and r['hash'] < 2**64
    assert n <= r['blocks'] <= 10*n
    assert r['hits'] <= r['queries'] <= r['blocks']
    assert r['lookup_mc'] == 25*r['queries']
    assert r['joins'] + r['hits'] + r['copies'] <= r['blocks']
    assert r['extra_mc'] + r['base_mc'] <= r['ind_mc']
    assert 5*r['extra_mc'] <= r['ind_mc']
    assert (r['copies'] == 0) == (r['extra_mc'] == 0) == (r['accepted'] == 0)
    assert r['accepted'] <= min(r['offers'], r['copies'])
    assert r['offers'] <= r['epochs'] <= n
    assert r['tests'] >= r['epochs'] > 0
    assert abs(r['p95_ms']*10 - round(r['p95_ms']*10)) < 1e-7
    assert (r['p95_ms']-.05)*(n-95*n//100) <= n*r['mean_ms']+1e-5


def stream(root, env, seed, n, methods, counts, totals):
    stem = f'{env}_{seed}'
    scored = list(rows(root/f'scores_{stem}.csv', SCORES, env, seed))
    assert [r['method'] for r in scored] == methods
    scores = dict(zip(methods, scored))
    signatures = {tuple(r[k] for k in SIGNATURE) for r in scored}
    assert len(signatures) == 1
    path = root/'private'/f'{stem}.u16'
    assert path.stat().st_size == 2*n
    flags = np.fromfile(path, dtype='<u2')
    assert len(flags) == n and int(flags.max()) < 1 << len(methods)
    freq = np.bincount(flags)
    masks = np.arange(len(freq))
    bits = {m: (masks & (1 << i)) != 0 for i, m in enumerate(methods)}
    for i, (m, r) in enumerate(scores.items()):
        aggregate(r, n)
        assert int(freq[bits[m]].sum()) == r['on_time'], (stem, m)
        if methods == GUARD:
            guard_checks(env, m, r, (flags & (1 << i)) != 0)
        else:
            joint_checks(m, r)
        totals[m].update({k: r[k] for k in TOTAL})
    pending = {(m, ref) for i, m in enumerate(methods) for ref in methods[:i]}
    for p in rows(root/f'pairs_{stem}.csv', PAIRS, env, seed):
        a, b = p['new'], p['reference']
        pending.remove((a, b))
        won = int(freq[bits[a] & ~bits[b]].sum())
        lost = int(freq[bits[b] & ~bits[a]].sum())
        assert (p['n'], p['rescued'], p['harmed'], p['net']) == (n, won, lost, won-lost)
        assert won-lost == scores[a]['on_time'] - scores[b]['on_time']
        counts['mask_pairs'] += 1
        counts['paired_tasks'] += n
    assert not pending
    counts.update(streams=1, requests=n, arms=len(methods), flags=n*len(methods))
    return signatures.pop()


def audit(root, seeds, cases, methods):
    assert 1 < len(methods) <= 16 and len(set(methods)) == len(methods)
    stamp = root/'complete.json'
    if stamp.exists():
        run = json.loads(stamp.read_text())
        assert run['panel'] == root.name and run['seeds'] == list(seeds)
    expected = {f'{env}_{s}' for env in cases for s in seeds}
    for prefix in ('scores_', 'pairs_'):
        assert {p.stem[len(prefix):] for p in root.glob(prefix+'*.csv')} == expected
    assert {p.stem for p in (root/'private').glob('*.u16')} == expected
    counts = Counter()
    totals = {m: Counter() for m in methods}
    hashes = {env: set() for env in cases}
    for seed in seeds:
        inputs = {}
        for env, n in cases.items():
            try:
                sig = stream(root, env, seed, n, methods, counts, totals)
                assert sig[0] not in hashes[env]
                hashes[env].add(sig[0])
                inputs[env] = sig
            except Exception as err:
                raise RuntimeError(f'Audit failed for {root.name}/{env}_{seed}') from err
        prefix, bands = ('g', BANDS) if methods == GUARD else ('j', JOINT_BANDS)
        workloads=dict(SIZES)
        if root.name=="Confirm":
            workloads['g_mix']=5760
            bands=[5,10,15,25,50,100]
        if root.name=="Stress":
            spec=json.loads(Path('stress.json').read_text())
            workloads={'g_'+key:n for key,n in spec['requests'].items()}
            bands=spec['mbps']
            assert methods==spec['methods']
            assert inputs['j_jitter_10'][1:] == inputs['j_mix_10'][1:]
        for workload in workloads:
            assert len({inputs[f'{prefix}_{workload[2:]}_{bw}'] for bw in bands}) == 1
            counts['matched_bandwidth_groups'] += 1
        assert inputs[prefix+'_stream_10'][1:] == inputs[prefix+'_batch_10'][1:]
        if methods == GUARD:
            assert inputs['g_conflict'] != inputs['g_clear']
    assert counts['streams'] == len(expected)
    assert counts['requests'] == sum(cases.values())*len(seeds)
    arms = len(methods)
    assert counts['mask_pairs'] == len(expected)*arms*(arms-1)//2
    assert counts['paired_tasks'] == counts['requests']*arms*(arms-1)//2
    assert all(t['n'] == counts['requests'] for t in totals.values())
    return dict(stage=root.name, seeds=len(seeds), environments=len(cases),
                methods=methods, totals_by_method=totals, **counts)


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['Guard', 'Joint'])
    stage = parser.parse_args().stage
    root = Path('runs', stage)
    protocol = json.loads(Path('protocol.json').read_text())[stage]
    assert set(protocol['workloads']) == {w[2:] for w in SIZES}
    if stage == 'Guard':
        seeds, bands, cases, methods = range(9100, 9130), BANDS, guard_cases(), GUARD
    else:
        seeds, bands, cases, methods = range(9200, 9230), JOINT_BANDS, joint_cases(), JOINT
        assert protocol['capacity_kb'] == 3600
    assert protocol['range'] == [seeds.start, seeds.stop] and tuple(protocol['mbps']) == bands
    report = audit(root, seeds, cases, methods)
    dest = Path('checks')
    dest.mkdir(exist_ok=True)
    (dest/(stage+'.json')).write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'totals_by_method'}))


if __name__ == '__main__':
    main()
