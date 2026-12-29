"""Audit He frame aggregates, objective and budget constraints, and B80 replay."""
import argparse
import csv
import math
from pathlib import Path

NATIVE = {"prop", "restart", "density", "static", "nor", "noc_half"}
COMMON = {"prop", "independent", "merge", "adaptive", "always"}
MASK = (1 << 64) - 1


def capacities(seed):
    """Independent std::mt19937_64 first 30 outputs, before any Normal draws."""
    x = [6700019 + seed]
    for i in range(1, 312):
        x.append((6364136223846793005 * (x[-1] ^ (x[-1] >> 62)) + i) & MASK)
    size = []
    for i in range(30):
        low = (1 << 31) - 1
        y = (x[i] & ~low) | (x[i+1] & low)
        z = x[i+156] ^ (y >> 1) ^ (0xB5026F5AA96619E9 if y & 1 else 0)
        z ^= (z >> 29) & 0x5555555555555555
        z ^= (z << 17) & 0x71D67FFFEDA60000
        z ^= (z << 37) & 0xFFF7EEE000000000
        z ^= z >> 43
        if i % 3 == 1:
            size.append(1_000_000 + z % 3_000_001)
    return size


def near(x, y):
    assert math.isclose(float(x), float(y), rel_tol=1e-10, abs_tol=1e-9), (x, y)


def table(path, seed):
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            assert None not in row and None not in row.values()
            assert int(row["seed"]) == seed
            yield row


def grouped(path, seed, methods):
    result = {}
    for row in table(path, seed):
        assert row["method"] not in result
        result[row["method"]] = row
    assert result.keys() == methods
    return result


def check_objective(row, slots, caps):
    assert int(row["slots"]) == slots
    u, kb = float(row["U"]), float(row["writes_GB"]) * 1_000_000
    assert 0 <= u <= 10 + 1e-10 and 0 <= kb <= sum(caps) + 1e-4
    # U = sum_n written_n / capacity_n, with written_n <= capacity_n.
    for descending in (False, True):
        left = kb
        bound = 0.
        for cap in sorted(caps, reverse=descending):
            bound += min(left, cap) / cap
            left -= min(left, cap)
        assert (u >= bound - 1e-9 if descending else u <= bound + 1e-9), (u, bound, kb)
    assert 0 <= int(row["search_cells"]) <= slots * 50
    assert 5 * slots <= int(row["active_cells"]) <= slots * 50
    assert 0 <= int(row["steps"]) <= 25 * (slots - int(row["unstable"]))
    assert 0 <= int(row["resets"]) <= slots
    assert float(row["pgd_gain_s"]) >= -1e-10
    for prefix in ("", "true_"):
        bad = int(row[prefix + "unstable"])
        d, j, conditional = (row[prefix + k] for k in ("D_s", "J_s", "stable_D_s"))
        assert 0 <= bad <= slots
        if bad:
            assert d == j == ""
        else:
            near(d, conditional)
            near(j, float(d) + .1 * u)
        if bad == slots:
            assert conditional == ""
        else:
            assert 0 < float(conditional) < math.inf
    if row["method"] == "nor":
        assert not u and not kb and not int(row["search_cells"])
        for key in ("D_s", "stable_D_s", "J_s", "unstable"):
            assert row[key] == row["true_" + key]
    if row["method"] == "noc_half":
        assert not int(row["steps"]) and int(row["active_cells"]) == slots * 50


def check(root, seed, nf, matched=None, public=False):
    native = grouped(root / f"he_native_{seed}.csv", seed, NATIVE)
    common = grouped(root / f"he_common_{seed}.csv", seed, COMMON)
    frames = [{} for _ in range(nf)]
    caps = capacities(seed)
    for row in table(root / f"he_frames_{seed}.csv", seed):
        f, m = int(row["frame"]), row["method"]
        assert 1 <= f <= nf and m in NATIVE and m not in frames[f-1]
        frames[f-1][m] = row
        assert int(row["shock"]) == (f in (17, 33))
        check_objective(row, 60, caps)
        near(float(row["writes_GB"]) * 1e6, round(float(row["writes_GB"]) * 1e6))
        if (f == 1 or m == "static" and f > 2):
            assert float(row["writes_GB"]) == 0
        if m == "prop":
            rounds, proposed, accepted, skipped = (int(row[k]) for k in
                                                  ("am_rounds", "proposed", "accepted", "skipped"))
            assert 0 <= rounds <= 3 and 0 <= accepted <= proposed <= 10 * rounds
            assert proposed + skipped in (10 * rounds, 10 * rounds + 1)
            assert 0 <= float(row["am_final"]) <= float(row["am_initial"]) + 1e-8
            if f <= 2:
                assert rounds == proposed == accepted == skipped == 0
    fingerprint = 1469598103934665603
    for group in frames:
        assert group.keys() == NATIVE
        hashes = {int(row["hash"]) for row in group.values()}
        assert len(hashes) == 1
        fingerprint = ((fingerprint ^ hashes.pop()) * 1099511628211) & MASK
        for key in ("writes_GB", "U"):
            assert group["prop"][key] == group["restart"][key]
    scored = frames[4:]
    for m, total in native.items():
        check_objective(total, 60 * len(scored), caps)
        rows = [group[m] for group in scored]
        for key in ("unstable", "true_unstable", "search_cells", "active_cells", "steps", "resets"):
            assert int(total[key]) == sum(int(x[key]) for x in rows), (m, key)
        for key in ("U", "writes_GB"):
            near(total[key], math.fsum(float(x[key]) for x in rows) / len(rows))
        for prefix in ("", "true_"):
            bad, key = prefix + "unstable", prefix + "stable_D_s"
            stable = int(total["slots"]) - int(total[bad])
            if stable:
                weighted = math.fsum((60 - int(x[bad])) * float(x[key] or 0.) for x in rows)
                near(total[key], weighted / stable)
                if not prefix:
                    gain = math.fsum((60 - int(x[bad])) * float(x["pgd_gain_s"]) for x in rows)
                    near(total["pgd_gain_s"], gain / stable)
    n = int(common["prop"]["n"])
    assert n > 0 and 0 <= int(common["prop"]["prop_offsite"]) <= n
    for m, row in common.items():
        assert int(row["hash"]) == fingerprint and int(row["n"]) == n
        assert 0 <= int(row["on_time"]) <= n
        assert 0 <= int(row["local_hits"]) <= int(row["hits"]) <= int(row["queries"]) <= n
        assert int(row["search_mc"]) == 25 * int(row["queries"])
        assert 0 <= float(row["mean_queue_ms"]) <= float(row["mean_ms"])
        assert int(row["tx_kb"]) >= 0 and float(row["p95_ms"]) > 0
        computed = n - int(row["hits"]) - int(row["merged"])
        assert computed * 200 <= int(row["base_mc"]) <= computed * 600
        if m in ("prop", "independent"):
            assert int(row["merged"]) == 0
        if m in ("independent", "merge"):
            assert int(row["queries"]) == int(row["write_kb"]) == 0
        else:
            kind = "prop" if m == "prop" else "density"
            kb = sum(round(float(f[kind]["writes_GB"]) * 1e6) for f in scored)
            assert int(row["write_kb"]) == kb
    assert int(common["always"]["queries"]) == n
    if not public:
        mask = (root / "private" / f"prop_{seed}.u8").read_bytes()
        passed = mask.count(1)
        assert len(mask) == mask.count(0) + passed == n
        assert passed == int(common["prop"]["on_time"])
    if matched:
        rows = [x for x in table(matched / f"methods_{seed}.csv", seed)
                if x["env"] == "B80" and x["method"] == "full"]
        assert len(rows) == 1 and int(rows[0]["hash"]) == fingerprint and int(rows[0]["n"]) == n
    return n


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("runs/He"))
    parser.add_argument("--matched", type=Path, help="joint B folder with methods_SEED.csv")
    parser.add_argument("--start", type=int, default=6200)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--frames", type=int, default=48)
    parser.add_argument("--public", action="store_true", help="skip private delivery masks")
    args = parser.parse_args()
    assert args.count > 0 and 5 <= args.frames <= 48
    total = 0
    for i in range(args.start, args.start + args.count):
        try:
            total += check(args.root, i, args.frames, args.matched, args.public)
        except Exception as exc:
            raise RuntimeError(f"He audit failed at seed {i}") from exc
    print(f"He accounting OK for {args.count} seeds, {args.frames} frames per seed, "
          f"{total} measured requests, private={not args.public}, joint B={bool(args.matched)}")
