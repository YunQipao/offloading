"""Construct private event traces for conditional cache coverage, not deadline replays."""
from pathlib import Path
import os

import numpy as np
import pandas as pd

from redcheck import PARTS, COLUMNS

DURATION = ["compile_duration_ms", "queue_duration_ms", "execution_duration_ms"]


def events(q, meta):
    if not q.instance_id.eq(meta.instance_id).all() or not q.query_id.is_unique:
        raise ValueError("Wrong instance or duplicate query")
    q = q.loc[q.was_aborted.eq(0)].sort_values("arrival_timestamp", kind="stable")
    assert len(q) == meta.queries - meta.was_aborted
    # Local ordinal IDs depend on arrival order only, never on future reuse.
    at = q.arrival_timestamp.dt.as_unit("ns").astype("int64").to_numpy()
    key = np.arange(len(q), dtype="int64")
    cached = q.was_cached.eq(1).to_numpy(dtype=bool)
    source = pd.Index(q.query_id).get_indexer(q.cache_source_query_id)
    valid = cached & (source >= 0) & (~cached[source]) & (at[source] < at)
    assert valid.sum() == meta.valid
    key[valid] = source[valid]
    assert len(np.unique(key[valid])) == meta.valid_sources

    d = q[DURATION].astype("float64")
    missing = int(d.isna().any(axis=1).sum())
    # Where one time component is unreported, use the other measured terms.
    ms = d.fillna(0).sum(axis=1).to_numpy()
    assert np.isfinite(ms).all() and (ms >= 0).all()
    done = at + np.ceil(ms * 1.e6).astype("int64")
    assert (done >= at).all()
    ready = valid & (done[key] < at)
    # Even an early consumer cannot publish a result before the original producer.
    finish = np.maximum(done, done[key])
    assert np.all(finish >= at)
    return pd.DataFrame(dict(at_ns=at, finish_ns=finish, key=key,
                             cached=cached.astype(int), valid=valid.astype(int),
                             ready=ready.astype(int))), missing


def main():
    root = Path("checks")
    audit = pd.read_csv(root / "redcheck.csv")
    assert tuple(sorted(audit.instance_id)) == PARTS
    for x in audit.itertuples(index=False):
        path = Path("data/reddata") / f"{x.instance_id}.parquet"
        a, missing = events(pd.read_parquet(path, columns=COLUMNS+DURATION), x)
        a.to_csv(root / f"sql_{x.instance_id}.csv", index=False)
        print(x.instance_id, "requests", len(a), "valid", a.valid.sum(),
              "ready", a.ready.sum(), "partial_duration", missing, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    os.umask(0o077)
    main()
