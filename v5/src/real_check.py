"""Audit private replay inputs, public tables and CI pairings from v5.

SQL policy outcomes are checked against eligibility and capacity bounds. CI
delivery flags are recounted by original task position and day. This does
not reproduce individual schedules or infer latency percentiles from flags.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path
import csv
import json

import numpy as np
import pandas as pd

REAL = Path('runs/Real')
CHECK = Path('checks')
IDS = (10, 37, 66, 73, 101, 104, 105, 113, 135, 139, 157)
METHODS = ('hybrid', 'cap', 'lru', 'density', 'cold', 'zero')
RESOURCES = list(product((4, 10), (64, 256)))


def table(path, index):
    rows = {}
    with path.open() as stream:
        for row in csv.DictReader(stream):
            rec = {k: v if k in ('day', 'method') else int(v) for k, v in row.items()}
            key = tuple(rec.pop(k) for k in index.split())
            assert key not in rows and all(v >= 0 for v in rec.values()), (path, key)
            rows[key] = rec
    return rows


def source_sql(i):
    """Use keyed lookup on all original rows before filtering cancellations."""
    durations = ['compile_duration_ms', 'queue_duration_ms', 'execution_duration_ms']
    cols = ['instance_id', 'query_id', 'arrival_timestamp', 'was_cached',
            'was_aborted', 'cache_source_query_id']
    q = pd.read_parquet(f'data/reddata/{i}.parquet', columns=cols + durations)
    assert q.instance_id.eq(i).all() and q.query_id.is_unique
    assert q[cols[:-1]].notna().all().all()
    assert q[['was_cached', 'was_aborted']].isin([0, 1]).all().all()
    q = q.sort_values('arrival_timestamp', kind='stable').reset_index(drop=True)
    at = q.arrival_timestamp.to_numpy(dtype='datetime64[ns]').astype('int64')
    days = at // 86_400_000_000_000
    cached = q.was_cached.to_numpy(dtype=bool)
    aborted = q.was_aborted.to_numpy(dtype=bool)
    by_id = pd.Series(q.index, index=q.query_id)
    src = q.cache_source_query_id.map(by_id).fillna(-1).to_numpy(dtype='int64')
    located = cached & (src >= 0)
    valid = located & ~aborted & ~aborted[src] & ~cached[src] & (at[src] < at)
    cross = days[src] != days
    red = dict(queries=len(q), was_cached=int(cached.sum()), was_aborted=int(aborted.sum()),
               located=int(located.sum()), valid=int(valid.sum()),
               valid_sources=len(np.unique(src[valid])), cross_day=int((valid & cross).sum()),
               active_days=len(np.unique(days)))
    # After cancellations, the surviving producer's position becomes the local key.
    take = ~aborted
    pos = np.where(valid, src, np.arange(len(q)))
    key = take.cumsum()[pos] - 1
    ms = q[durations].astype(float).fillna(0).to_numpy().sum(axis=1)
    assert np.isfinite(ms).all() and (ms >= 0).all()
    done = at + np.ceil(ms * 1e6).astype('int64')
    finish = np.maximum(done, done[pos])
    ready = valid & (done[pos] < at)
    trace = pd.read_csv(CHECK / f'sql_{i}.csv')
    for col, expected in dict(at_ns=at, finish_ns=finish, key=key, cached=cached,
                              valid=valid, ready=ready).items():
        assert np.array_equal(trace[col].to_numpy(), expected[take]), (i, col)
    period = 1_800_000_000_000
    frames = int(finish[take].max() // period - at[take].min() // period + 1)
    base = dict(requests=int(take.sum()), cached=int(cached[take].sum()), valid=red['valid'],
                ready=int(ready.sum()), frames=frames)
    return red, base


def sql():
    red = table(CHECK / 'redcheck.csv', 'instance_id')
    scores = table(REAL / 'sql.csv', 'instance_id capacity method')
    assert set(red) == set(product(IDS))
    assert set(scores) == set(product(IDS, (256, 1024), ('lru', 'lru2', 'density', 'cap')))
    total = Counter()
    for i in IDS:
        origin, base = source_sql(i)
        assert origin == red[i,], i
        total.update(origin)
        total.update({k: base[k] for k in ('requests', 'cached', 'ready')})
        for cap, method in product((256, 1024), ('lru', 'lru2', 'density', 'cap')):
            r = scores[i, cap, method]
            assert all(r[k] == n for k, n in base.items()), (i, cap, method)
            assert r['covered'] <= r['ready'] <= r['valid'] <= r['cached'] <= r['requests']
            assert r['max_fill'] <= min(cap, r['writes'])
            assert r['max_frame_writes'] <= r['writes'] <= r['max_frame_writes'] * r['frames']
            if method in ('density', 'cap'):
                limit = cap if method == 'density' else cap * 8 // 100
                assert r['max_frame_writes'] <= limit and r['writes'] <= limit * (r['frames'] - 1)
            else:
                assert r['writes'] + r['covered'] <= r['requests']
                keys = r['requests'] - r['valid'] if method == 'lru' else origin['valid_sources']
                assert r['max_fill'] == min(keys, cap)
                assert keys <= r['writes'] <= (r['requests'] if method == 'lru' else r['valid'])
    total['instance_days'] = total.pop('active_days')
    return dict(instances=len(red), configurations=len(scores), **total)


def source_ci():
    folder = Path('data/firedata')
    raw = (folder / 'firefox.jsonl').read_bytes()
    digest = sha256(raw).hexdigest()
    assert digest == json.loads((folder / 'manifest.json').read_text())['consumer_sha256']
    observed = table(REAL / 'observed.csv', 'day')
    totals = json.loads((REAL / 'observed.json').read_text())
    dates = defaultdict(Counter)
    jobs, ids = [], set()
    for line in raw.splitlines():
        x = json.loads(line)
        assert x['id'] not in ids and x['deadline'] > x['created']
        ids.add(x['id'])
        d = dates[x['day']]
        d['all'] += 1
        d[x['state']] += 1
        d['retries'] += x['runs'] > 1
        d['late_resolved'] += x['resolved'] is not None and x['resolved'] > x['deadline']
        d['met_observed'] += x['state'] == 'completed' and x['resolved'] <= x['deadline']
        d['h24'] += x['deadline'] - x['created'] == 86400000
        d['all_refs'] += len(x['inputs'])
        if x['runs'] == 1 and x['state'] == 'completed' and x['inputs']:
            jobs.append(x)
            d['selected'] += 1
            d['refs'] += len(x['inputs'])
            d['run_ms'] += x['resolved'] - x['started']
            d['queue_ms'] += x['started'] - x['scheduled']
    assert set(observed) == set(product(dates))
    for day, d in dates.items():
        assert dict(observed[day,]) == {k: d[k] for k in observed[day,]}, day
    idx = {x['id']: j for j, x in enumerate(jobs)}
    refs, producer, targets = Counter(), {}, defaultdict(set)
    order = defaultdict(list)
    ndeps = 0
    with (CHECK / 'ci_input.txt').open() as f:
        n, keys = map(int, f.readline().split())
        assert n == len(jobs)
        for j, x in enumerate(jobs):
            order[x['day']].append(j)
            deps = [idx[k] for k in x['deps'] if k in idx]
            ndeps += len(deps)
            objects = [k for u, k in x['inputs']]
            assert len(set(objects)) == len(objects)
            for u, k in x['inputs']:
                assert u in x['deps'] and producer.setdefault(k, u) == u
                refs[k] += 1
                targets[k].add(x['day'])
            day, *fields = f.readline().split()
            assert day == x['day']
            assert list(map(int, fields)) == [x['scheduled'], x['deadline'], x['resolved']-x['started'],
                                              len(deps), *deps, len(objects), *objects]
        assert not f.read().strip() and max(refs) + 1 == keys
    expect = dict(clean_sha256=digest, days=len(dates), replay_days=len(order),
                  sources=len(set(producer.values())), artifacts=len(refs),
                  shared=sum(v > 1 for v in refs.values()),
                  cross_day=sum(len(s) > 1 for s in targets.values()), internal_deps=ndeps)
    expect.update({k: sum(d[k] for d in dates.values()) for k in next(iter(observed.values()))})
    assert expect == totals
    return totals, dates, order


def ci():
    meta, dates, order = source_ci()
    scores = table(REAL / 'ci.csv', 'workers slots method')
    days = table(REAL / 'ci_days.csv', 'workers slots method day')
    assert set(scores) == {(v, s, m) for v, s in RESOURCES for m in METHODS}
    assert set(days) == {(*k, d) for k in scores for d in order}
    n = meta['selected']
    pairs, flags = [], {}
    for v, s in RESOURCES:
        for m in METHODS:
            r = scores[v, s, m]
            bits = np.fromfile(REAL / 'private' / f'ci_{v}_{s}_{m}.u8', dtype=np.uint8)
            assert len(bits) == n == r['n'] and bits.max() <= 1 and bits.sum() == r['on_time']
            flags[v, s, m] = bits.astype(bool)
            summed = Counter()
            for day, rows in order.items():
                a = days[v, s, m, day]
                assert a['n'] == len(rows) and a['on_time'] == bits[rows].sum(), (v, s, m, day)
                refs = dates[day]['refs']
                assert a['local'] + a['remote'] + a['origin'] == refs
                if m in ('zero', 'cold'):
                    assert a['origin'] == refs
                if m == 'density':
                    assert not a['remote']
                stage = 1000 * a['remote'] + 4000 * a['origin']
                stage = 0 if m == 'zero' else stage + (0 if m == 'cold' else 5 * refs)
                assert a['stage_ms'] == stage
                assert a['total_ms'] == a['queue_ms'] + dates[day]['run_ms'] + stage
                summed.update(a)
            assert all(r[k] == count for k, count in summed.items())
            assert 0 < r['p95_ms'] * (n - 95*n//100) <= r['total_ms']
            assert r['fast_writes'] <= (meta['refs'] if m in ('lru', 'hybrid') else 0)
            if m in ('zero', 'cold', 'lru'):
                assert not r['slow_writes']
            if s == 256 and m in ('zero', 'cold'):
                assert scores[v, 64, m] == r and np.array_equal(flags[v, 64, m], bits)
        for new, ref in combinations(METHODS, 2):
            a, b = flags[v, s, new], flags[v, s, ref]
            rescued, harmed = int((a & ~b).sum()), int((b & ~a).sum())
            net = scores[v, s, new]['on_time'] - scores[v, s, ref]['on_time']
            assert rescued - harmed == net
            pairs.append((v, s, new, ref, n, rescued, harmed, net))
    assert len(pairs) == 60
    return dict(configurations=len(scores), day_rows=len(days), flags=n*len(flags),
                comparisons=len(pairs), **meta), pairs


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    ci_report, pairs = ci()
    result = dict(CI=ci_report, SQL=sql())
    with (REAL / 'ci_pairs.csv').open('w') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow('workers slots new reference n rescued harmed net'.split())
        writer.writerows(pairs)
    (CHECK / 'real_audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
