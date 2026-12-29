"""Audit observed Redset cache references independently of the simulation.

Run from v5 with python -B src/redcheck.py. Read only the six fields required
for the linkage audit and export one aggregate row per instance, never IDs.
"""
import json
from pathlib import Path

import pandas as pd

PARTS = (10, 37, 66, 73, 101, 104, 105, 113, 135, 139, 157)
COLUMNS = ["instance_id", "query_id", "arrival_timestamp", "was_cached",
           "was_aborted", "cache_source_query_id"]


def count_instance(q, instance):
    if q.empty or q[COLUMNS[:-1]].isna().any().any():
        raise ValueError(f"{instance}: missing required observations")
    if not q.instance_id.eq(instance).all() or not q.query_id.is_unique:
        raise ValueError(f"{instance}: wrong partition or nonunique query ID")
    if not q[["was_cached", "was_aborted"]].isin([0, 1]).all().all():
        raise ValueError(f"{instance}: invalid status value")

    # Preserve in-partition identity. An aborted consumer may have a source
    # record, so count links before removing either endpoint's aborted status.
    cols = ["cache_source_query_id", "arrival_timestamp", "was_aborted"]
    hits = q.loc[q.was_cached.eq(1), cols]
    ref = hits.dropna(subset=["cache_source_query_id"]).copy()
    # Parquet readers may return nullable source IDs as floats. Convert only
    # nonmissing integral values, avoiding an accidental truncation match.
    key = ref.cache_source_query_id.astype("int64")
    if not key.eq(ref.cache_source_query_id).all():
        raise ValueError(f"{instance}: nonintegral source ID")
    ref["cache_source_query_id"] = key
    sources = q[["query_id", "arrival_timestamp", "was_cached", "was_aborted"]].rename(
        columns={"query_id": "cache_source_query_id", "arrival_timestamp": "source_at",
                 "was_cached": "source_cached", "was_aborted": "source_aborted"})
    linked = ref.merge(sources, on="cache_source_query_id", how="inner", validate="many_to_one")
    legal = linked.loc[
        linked.was_aborted.eq(0) & linked.source_aborted.eq(0) &
        linked.source_cached.eq(0) & linked.source_at.lt(linked.arrival_timestamp)
    ]
    cross = legal.source_at.dt.normalize().ne(legal.arrival_timestamp.dt.normalize())
    days = set(q.arrival_timestamp.dt.normalize().unique())
    row = dict(instance_id=instance, queries=len(q), was_cached=len(hits),
               was_aborted=int(q.was_aborted.eq(1).sum()), located=len(linked),
               valid=len(legal), valid_sources=legal.cache_source_query_id.nunique(),
               cross_day=int(cross.sum()), active_days=len(days))
    assert 0 <= row["valid_sources"] <= row["valid"] <= row["located"] <= row["was_cached"] <= len(q)
    assert 0 <= row["cross_day"] <= row["valid"]
    return row, days


def main():
    folder = Path("data/reddata")
    paths = sorted(folder.glob("*.parquet"), key=lambda p: int(p.stem))
    if [p.name for p in paths] != [f"{i}.parquet" for i in PARTS]:
        raise ValueError("Expected exactly the 11 prespecified numbered Redset partitions")
    rows, days = [], set()
    for p in paths:
        r, dates = count_instance(pd.read_parquet(p, columns=COLUMNS), int(p.stem))
        rows.append(r)
        days.update(dates)
    table = pd.DataFrame(rows)
    Path("checks").mkdir(exist_ok=True)
    table.to_csv("checks/redcheck.csv", index=False)
    total = {k: int(table[k].sum()) for k in table.columns if k not in ("instance_id", "active_days")}
    print(json.dumps(dict(instances=len(rows), dates=len(days),
                          instance_days=int(table.active_days.sum()), **total), sort_keys=True))


if __name__ == "__main__":
    main()
