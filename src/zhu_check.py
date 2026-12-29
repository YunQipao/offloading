"""Check native accounting, matched inputs, and per-job delivery masks."""
import argparse
import csv
import math
import struct
from collections import defaultdict
from pathlib import Path


def table(path):
    with path.open(encoding="utf8", newline="") as stream:
        yield from csv.DictReader(stream)


def near(a, b):
    assert math.isclose(float(a), float(b), abs_tol=1e-7), (a, b)


def check(root, seed, matched=None):
    def read(prefix):
        return table(root / f"{prefix}_{seed}.csv")

    shared = {}
    for r in read("zhu"):
        env = r["env"]
        assert env not in shared and r["method"] == "core_s" and int(r["seed"]) == seed
        mask = (root / "private" / f"{env}_{seed}.u16").read_bytes()
        passed = struct.unpack("<5000H", mask)
        assert set(passed) <= {0, 1} and sum(passed) == int(r["on_time"])
        assert int(r["n"]) == 5000 and int(r["epochs"]) == 100
        assert int(r["hits"]) == int(r["extra_mc"]) == int(r["extra_n"]) == 0
        shared[env] = r
    assert len(shared) == 8
    if matched:
        seen = set()
        for r in table(matched / f"methods_{seed}.csv"):
            if r["env"] not in shared:
                continue
            ref = shared[r["env"]]
            for key in ("seed", "env", "hash", "n", "blocks", "base_mc"):
                assert r[key] == ref[key], (seed, key, r["env"], r["method"])
            assert r["mc"] == ref["independent_mc"]
            if r["method"] == "merge":
                assert r["joins"] == ref["merged"]
            seen.add(r["env"])
        assert seen == set(shared)
    frames = defaultdict(list)
    tallies = ("hits", "computed", "merged", "blocks", "refreshed", "scaled_calls", "n")
    means = ("total_cost", "delay_cost", "cache_cost", "cpu_seconds",
             "refresh_seconds", "mean_ms", "used_pct", "mean_us")
    for r in read("zframes"):
        group = frames[r["env"], r["method"]]
        assert len(group) == int(r["slot"]) and int(r["seed"]) == seed
        assert int(r["n"]) == 50
        assert int(r["blocks"]) == sum(int(r[k]) for k in ("hits", "merged", "computed"))
        near(float(r["delay_cost"]) + float(r["cache_cost"]), r["total_cost"])
        near((float(r["mean_ms"]) / 1000 - 1) * 50, r["delay_cost"])
        near(100 * int(r["hits"]) / int(r["blocks"]), r["hit_pct"])
        assert 0 <= float(r["used_pct"]) <= 100
        if not group or r["method"] == "core_only":
            assert int(r["hits"]) == 0
        if len(group) == 99 or r["method"] not in {"core_vare_pre", "core_fifo_pre", "no_merge"}:
            assert int(r["refreshed"]) == 0 and float(r["refresh_seconds"]) == 0
        group.append(r)
    assert len(frames) == 56
    for r in read("native"):
        batch = frames.pop((r["env"], r["method"]))
        assert len(batch) == 100 and int(r["seed"]) == seed
        area = r["env"].split("_")[0]
        ref = shared[f"batch_{area}_1000_fixed"]
        assert all(x["hash"] == ref["hash"] for x in batch)
        assert r["hash"] == ref["hash"] and r["blocks"] == ref["blocks"]
        for key in means:
            near(sum(float(x[key]) for x in batch) / 100, r[key])
        for key in tallies:
            assert int(r[key]) == sum(int(x[key]) for x in batch), key
        near(100 * int(r["hits"]) / int(r["blocks"]), r["hit_pct"])
    assert not frames


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--matched", type=Path, help="joint A folder with methods_SEED.csv")
    parser.add_argument("--start", type=int, default=6200)
    parser.add_argument("--count", type=int, default=30)
    args = parser.parse_args()
    assert args.count > 0
    for seed in range(args.start, args.start + args.count):
        check(args.root, seed, args.matched)
    print(f"Zhu accounting OK for {args.count} seeds, joint A comparison={bool(args.matched)}")
