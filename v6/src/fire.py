"""New Firefox CI panel. Run from v6 with -B. Only aggregate results may be published."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, timedelta, timezone
import graphlib
import json
import os
from pathlib import Path
import sys

# Reuse the same public GETs, payload projection, rate limiter and ID mapping as v5.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "v5" / "src"))
import firefox as api

BEGIN = date(2026, 11, 1)
DATES = [BEGIN + timedelta(days=i) for i in range(21)]
TARGET = Path("data/firedata")
DAY_KEYS = ("all", "completed", "failed", "exception", "retries", "h24", "met_observed",
            "late_resolved", "all_refs", "drop_state", "drop_runs", "drop_no_input",
            "drop_clock", "drop_edge", "selected", "refs", "run_ms", "queue_ms",
            "internal_deps", "other_creation_day")


def groups(info):
    return [p["group"] for p in info["panels"] if p.get("group")]


def collect(prior):
    if TARGET.exists():
        raise FileExistsError(f"{TARGET} exists. Use prepare for an existing collection.")
    now = datetime.now(timezone.utc).isoformat()
    manifest = dict(started=now, begin=str(DATES[0]), end=str(DATES[-1]),
                    limit=api.LIMIT, panels=[])
    rows, seen = [], set()
    # A Taskcluster task belongs to a single task group. Local integers in v5
    # cannot be matched with those in the new panel.
    with ThreadPoolExecutor(max_workers=2) as pool:
        for info, batch in pool.map(api.panel, DATES):
            gid = info.get("group")
            if info.get("overflow"):
                raise ValueError("Push namespace list truncated; selection cannot be verified")
            if gid and (gid in prior or gid in groups(manifest)):
                raise ValueError(f"Duplicate task group on {info['day']}")
            manifest["panels"].append(info)
            info["duplicates"] = 0
            for x in batch:
                if x["id"] in seen:
                    info["duplicates"] += 1
                    continue
                seen.add(x["id"])
                rows.append(dict(x, day=info["day"]))
            print(info["day"], len(batch), info["duplicates"], info.get("skip",""), flush=True)
    if not rows:
        raise RuntimeError("No public rows returned")
    ids, objects = {}, {}
    projected = api.anonymize(rows, ids, objects)
    TARGET.mkdir(parents=True, exist_ok=False)
    manifest.update(consumer_count=len(projected), objects=len(objects),
                    consumer_sha256=api.write_records(TARGET / "firefox.jsonl", projected),
                    finished=datetime.now(timezone.utc).isoformat())
    (TARGET / "manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print("Consumer count", len(projected), "Digest", manifest["consumer_sha256"], flush=True)


def prepare(prior):
    manifest = json.loads((TARGET / "manifest.json").read_text())
    assert [p["day"] for p in manifest["panels"]] == list(map(str,DATES))
    assert manifest["limit"] == api.LIMIT and not any(p.get("overflow") for p in manifest["panels"])
    batch_groups = groups(manifest)
    assert len(batch_groups)==len(set(batch_groups)) and not prior.intersection(batch_groups)
    data = (TARGET / "firefox.jsonl").read_bytes()
    sha = api.digest(data)
    assert sha == manifest["consumer_sha256"]
    rows = [json.loads(line) for line in data.splitlines()]
    assert len(rows)==len({x["id"] for x in rows})==manifest["consumer_count"]
    days = {str(d): Counter() for d in DATES}
    choice, owners, freq, uses = [], {}, Counter(), defaultdict(set)
    for x in rows:
        d = x["day"]
        stats = days[d]
        assert 0 < x["created"] < x["deadline"]
        stats["all"] += 1
        stats[x["state"]] += 1
        stats["retries"] += x["runs"]>1
        stats["other_creation_day"] += str(datetime.fromtimestamp(x["created"]/1000, timezone.utc).date())!=d
        stats["h24"] += x["deadline"]-x["created"]==86400000
        stats["late_resolved"] += x["resolved"] is not None and x["resolved"]>x["deadline"]
        stats["met_observed"] += (x["state"]=="completed" and x["resolved"] is not None
                                  and x["resolved"]<=x["deadline"])
        stats["all_refs"] += len(x["inputs"])
        if x["state"]!="completed":
            stats["drop_state"] += 1
            continue
        if x["runs"]!=1:
            stats["drop_runs"] += 1
            continue
        if not x["inputs"]:
            stats["drop_no_input"] += 1
            continue
        if (any(x[k] is None for k in ("scheduled","started","resolved"))
                or not x["created"]<=x["scheduled"]<=x["started"]<x["resolved"]):
            stats["drop_clock"] += 1
            continue
        if not all(src in x["deps"] for src,k in x["inputs"]):
            stats["drop_edge"] += 1
            continue
        assert len({k for src,k in x["inputs"]})==len(x["inputs"])
        for src,k in x["inputs"]:
            assert k>0 and owners.setdefault(k,src)==src
            freq[k] += 1
            uses[k].add(d)
        stats["selected"] += 1
        stats["refs"] += len(x["inputs"])
        stats["run_ms"] += x["resolved"]-x["started"]
        stats["queue_ms"] += x["started"]-x["scheduled"]
        choice.append(x)
    if not choice:
        raise RuntimeError("No eligible tasks")
    index = {x["id"]:j for j,x in enumerate(choice)}
    parents = [[index[u] for u in x["deps"] if u in index] for x in choice]
    graphlib.TopologicalSorter(dict(enumerate(parents))).prepare()
    Path("checks").mkdir(exist_ok=True)
    stream = Path("checks/fire.txt")
    with stream.open("w") as out:
        print(len(choice), max(owners)+1, file=out)
        for x,deps in zip(choice,parents):
            days[x["day"]]["internal_deps"] += len(deps)
            print(x["day"], x["scheduled"], x["deadline"], x["resolved"]-x["started"],
                  len(deps), *deps, len(x["inputs"]), *[k for src,k in x["inputs"]], file=out)
    summary = {k:sum(day[k] for day in days.values()) for k in DAY_KEYS}
    summary.update(clean_sha256=sha, trace_sha256=api.digest(stream.read_bytes()), days=len(days),
                   replay_days=sum(bool(day["selected"]) for day in days.values()),
                   prior_groups=len(prior), prior_group_overlap=0 if prior else None,
                   sampled_groups=len(batch_groups), duplicates=sum(p.get("duplicates",0) for p in manifest["panels"]),
                   truncated=sum(bool(p.get("truncated")) for p in manifest["panels"]),
                   sources=len(set(owners.values())), artifacts=len(freq),
                   shared=sum(n>1 for n in freq.values()), shared_refs=sum(n for n in freq.values() if n>1),
                   cross_day=sum(len(a)>1 for a in uses.values()),
                   max_refs_per_task=max(len(x["inputs"]) for x in choice))
    assert summary["selected"]==len(choice) and summary["refs"]==sum(freq.values())
    for p in manifest["panels"]:
        agg = days[p["day"]]
        assert agg["all"]==p.get("sampled",0)-p.get("duplicates",0)
        assert agg["all"]==agg["selected"]+sum(agg[k] for k in DAY_KEYS if k.startswith("drop_"))
    Path("results").mkdir(exist_ok=True)
    with open("results/fire_observed.csv","w") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow(["day",*DAY_KEYS])
        for d,agg in days.items():
            w.writerow([d,*[agg[k] for k in DAY_KEYS]])
    body=json.dumps(summary, indent=2, sort_keys=True)
    Path("results/fire_observed.json").write_text(body+"\n")
    print(body)


def main():
    if not __debug__:
        raise RuntimeError("Python assertions required")
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("collect","prepare"))
    verify=parser.add_mutually_exclusive_group()
    verify.add_argument("--prior",type=Path,help="v5 private manifest.json")
    verify.add_argument("--no-prior",action="store_true",help="No prior archive, overlap unverified")
    args=parser.parse_args()
    prior=set()
    if not args.no_prior:
        old=json.loads((args.prior or Path("../v5/data/firedata/manifest.json")).read_text())
        if old.get("consumer_sha256")!="ff8f96f303860659480cf73e6c1b6340e574ada93c0e5d11e2951cba0c8f1bfb":
            raise ValueError("Expected v5 December reference panel")
        prior=set(groups(old))
        assert len(prior)==21
    if args.action=="collect":
        collect(prior)
    else:
        prepare(prior)


if __name__=="__main__":
    main()
