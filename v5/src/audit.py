"""Recount the private delivery flags and verify the public v5 aggregates.

The old cache trace's hash includes placement and the new one excludes it.
Validate shared outputs numerically instead of comparing incompatible hashes.
Latency and CPU figures are checked for consistency, not recoverable from bits.
"""
from collections import Counter
from pathlib import Path
import csv
import gzip
import json
import math
import numpy as np

CACHE = 'v4 static he free price cap joint strong mid'.split()
GUARD = 'merge old open new first fixed cpu'.split()
SIZES = dict(g_batch=5760, g_stream=5760, g_burst=4680, g_dense=7056,
             g_conflict=840, g_clear=840)
MASK = (1 << 64) - 1


def capacities(seed):
    """Rebuild the first 30 mt19937_64 draws, independent of the simulator."""
    x = [6700019 + seed]
    for i in range(1, 312):
        x.append((6364136223846793005 * (x[-1] ^ (x[-1] >> 62)) + i) & MASK)
    size = []
    for i in range(1, 30, 3):
        low = (1 << 31) - 1
        y = (x[i] & ~low) | (x[i+1] & low)
        z = x[i+156] ^ (y >> 1) ^ (0xB5026F5AA96619E9 if y & 1 else 0)
        z ^= (z >> 29) & 0x5555555555555555
        z ^= (z << 17) & 0x71D67FFFEDA60000
        z ^= (z << 37) & 0xFFF7EEE000000000
        z ^= z >> 43
        size.append(1_000_000 + z % 3_000_001)
    return size


def close(a, b):
    assert math.isclose(float(a), float(b), abs_tol=1e-8, rel_tol=1e-10), (a, b)


def read(path, seed, env):
    with path.open(newline='') as f:
        for r in csv.DictReader(f):
            assert int(r['seed']) == seed and r['env'] == env
            assert None not in r and None not in r.values()
            yield r


def frame_check(root, seed, env, scores, cfg, check):
    path = root / f'updates_{env}_{seed}.csv'
    caps = capacities(seed)
    rows = {m: [] for m in CACHE}
    limited = {'cap', 'joint', 'strong', 'mid'}
    for r in read(path, seed, env):
        f, m = int(r['frame']), r['method']
        assert f == len(rows[m])+1
        rows[m].append(r)
        n, kb = int(r['n']), int(r['write_kb'])
        u, peak, fill = [float(r[k]) for k in ('U', 'max_new_fraction', 'max_fill')]
        assert 0 <= peak <= fill + 1e-10 and 0 <= fill <= 1.
        assert peak - 1e-9 <= u <= len(caps)*peak + 1e-9
        assert 0 <= kb <= sum(caps) and math.isfinite(float(r['plan_ms'])) and float(r['plan_ms']) >= 0
        assert 0 <= int(r['local_hits']) <= int(r['global_hits']) <= n
        assert 0 <= int(r['accepted']) <= (30 if m=='he' else 10)
        if f <= 2 or m in ('v4','static'):
            assert int(r['accepted']) == 0
        if f == 1:
            assert int(r['global_hits']) == 0 and fill == 0
        if f == 1 or m == 'static' and f > 2:
            assert kb == 0 and u == peak == 0
        if f > 2 and m in limited:
            assert peak <= cfg['max_new_fraction'] + 1e-10
            check['bounded_frame_rows'] += 1
        # Given maximum per-site write fraction and total bytes, put the
        # writes on the largest or smallest stations first to bound U.
        for descending in (True, False):
            left, bound = kb, 0.
            for cap in sorted(caps, reverse=descending):
                take = min(left, peak*cap)
                left -= take
                bound += take/cap
            assert left < 1e-4
            assert u >= bound-1e-9 if descending else u <= bound+1e-9
        check['update_rows'] += 1
    for m, history in rows.items():
        assert len(history) == cfg['frames']
        for i,r in enumerate(history):
            assert r['n'] == rows['v4'][i]['n']
            if i == 1 or m == 'joint':
                ref = rows['cap'][i]
                for k in ['write_kb','U','max_new_fraction','max_fill','global_hits','local_hits','accepted']:
                    assert ref[k] == r[k], (m, i+1, k)
        scored = history[cfg['warmup']:]
        for k in ['n','write_kb']:
            assert sum(int(r[k]) for r in scored) == int(scores[m][k])
        close(math.fsum(float(r['U']) for r in scored), scores[m]['U'])
        assert int(scores[m]['hits']) <= sum(int(r['global_hits']) for r in scored)


def panel(root, seed, env, check, cfg=None):
    names = CACHE if cfg else GUARD
    stem = f'{env}_{seed}'
    ordered = list(read(root / f'scores_{stem}.csv', seed, env))
    assert [r['method'] for r in ordered] == names
    scores = dict(zip(names, ordered))
    for k in ['hash','n','ind_mc','blocks']:
        assert len({r[k] for r in ordered}) == 1
    n = int(ordered[0]['n'])
    assert n > 0 and SIZES.get(env,n) == n
    path = root / 'private' / f'{stem}.u16'
    assert path.stat().st_size == 2*n
    flags = np.fromfile(path, dtype='<u2')
    hist = np.bincount(flags)
    assert len(hist) <= 2**len(names) and hist.sum() == n
    masks = np.arange(len(hist))
    bits = {m:(masks & (1<<i)) != 0 for i,m in enumerate(names)}
    for m,r in scores.items():
        assert hist[bits[m]].sum() == int(r['on_time'])
        assert all(math.isfinite(float(r[k])) and float(r[k]) >= 0 for k in r if k not in ('method','env'))
        assert n <= int(r['blocks']) <= 10*n
        assert int(r['hits']) <= int(r['queries']) <= int(r['blocks'])
        assert int(r['lookup_mc']) == 25 * int(r['queries'])
        assert int(r['base_mc']) + int(r['extra_mc']) <= int(r['ind_mc'])
        assert int(r['accepted']) <= min(int(r['offers']), int(r['copies']))
        assert int(r['offers']) <= int(r['epochs']) <= n
        assert int(r['tests']) >= int(r['epochs']) > 0
        if cfg:
            assert int(r['blocks']) == n
        else:
            assert int(r['queries']) == int(r['write_kb']) == float(r['U']) == 0
            if m=='merge':
                assert int(r['extra_mc']) == int(r['copies']) == 0
            if env in ('g_conflict','g_clear'):
                target = (600 if env=='g_conflict' else 840) if m in ('old','open') else 720
                assert int(r['on_time']) == target
    pairs = {(m,v) for i,m in enumerate(names) for v in names[:i]}
    for p in read(root / f'pairs_{stem}.csv', seed, env):
        u,v = p['new'],p['reference']
        pairs.remove((u,v))
        won = int(hist[bits[u] & ~bits[v]].sum())
        lost = int(hist[~bits[u] & bits[v]].sum())
        assert [int(p[k]) for k in ('n','rescued','harmed','net')] == [n,won,lost,won-lost]
        assert won-lost == int(scores[u]['on_time'])-int(scores[v]['on_time'])
        check['mask_pairs'] += 1
    assert not pairs
    if cfg:
        frame_check(root,seed,env,scores,cfg,check)
    check['requests'] += n
    check['arms'] += len(names)
    check['streams'] += 1
    return scores


def v4(path, tag):
    with gzip.open(Path('../results') / (path+'.csv.gz'),'rt',newline='') as f:
        return {(int(r['seed']),r['method']):r for r in csv.DictReader(f) if r['env']==tag}


def compare(now, before, writes=False):
    # Guard runs intentionally turn off directory refreshes, even in the
    # two v4 arms that paid for maintaining an unused directory.
    keys = 'n on_time blocks base_mc extra_mc lookup_mc queries hits joins copies tx_kb offers accepted epochs tests'.split()
    if writes: keys.append('write_kb')
    for key in keys:
        assert int(now[key]) == float(before[key]), (key, now[key], before[key])
    assert int(now['ind_mc']) == float(before['mc'])
    for key in ('mean_ms','p95_ms'):
        close(now[key],before[key])


def main():
    protocol = json.loads(Path('protocol.json').read_text())
    old = v4('limits','external_10')
    summary = {}
    for spec in protocol['experiments']:
        stage = spec['stage']
        if stage not in ('Cache','Guard'): continue
        check = Counter()
        root = Path('runs') / stage
        stamp = json.loads((root/'complete.json').read_text())
        seeds = [s for a,b in spec['seeds'] for s in range(a,b)]
        assert stamp['stage']==stage and stamp['seeds']==seeds and len(set(seeds))==len(seeds)
        for seed in seeds:
            if stage == 'Cache':
                envs = ['b_switch' if 8050<=seed<8100 else 'b80']
            elif seed < 7500:
                envs = ['g_'+ 'xyz'[(seed-7200)//100]]
            else:
                envs = list(SIZES)
            for env in envs:
                try:
                    data = panel(root,seed,env,check,protocol['cache'] if stage=='Cache' else None)
                    if stage=='Guard' and seed<7500:
                        for m,ref in [('merge','merge'),('old','async_bounded'),('open','async_bounded_open')]:
                            compare(data[m],old[seed,ref])
                            check['v4_regression_arms'] += 1
                except Exception as e:
                    raise RuntimeError(f'Failed at {stage} {env} {seed}') from e
        for pattern in ['scores_*.csv','pairs_*.csv','private/*.u16']:
            assert len(list(root.glob(pattern)))==check['streams']
        if stage=='Cache':
            assert len(list(root.glob('updates_*.csv')))==check['streams']
        summary[stage] = dict(check)
    assert set(summary)=={'Cache','Guard'}
    check = Counter()
    now = panel(Path('runs/Verify'),6200,'b80',check,protocol['cache'])
    old_b = v4('methods','B80')
    compare(now['v4'],old_b[6200,'async_full'],True)
    assert int(now['he']['write_kb']) == float(old_b[6200,'prop']['write_kb'])
    summary['Verify'] = dict(check, v4_async_full_matched=True, he_write_kb=int(now['he']['write_kb']))
    out = json.dumps(summary,indent=2,sort_keys=True)+'\n'
    Path('checks').mkdir(exist_ok=True)
    Path('checks/audit.json').write_text(out)
    print(out)


if __name__ == '__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
