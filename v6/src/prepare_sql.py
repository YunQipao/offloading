"""Acquire frozen Redset partitions, audit links and make private replay inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "v5/src"))
import redset

BASE = "https://redshift-downloads.s3.amazonaws.com/redset/serverless/parts/"
# All 200 objects were listed first. The only filter is 500000 <= bytes < 25000000.
HOLDOUT = {
    0: (6406476, "9bac569d44992b49cd9a5416e880da5b", "7e596d6d64bd52e8c24846dac463f331dc9cb0c616bc29c48bbbb7a410f10202"),
    1: (21729090, "5e8f6c111473c3aa676c4e44eadeba12-3", "deccbe525507ba3cbb3df6154cf0c995d86b7902ebd7b9b5379f7c791ff8bff2"),
    2: (3110790, "ff8aa60dce3012aa5117901bd8d88d4d", "a67bdf208c4081e95cc799509e5ba713ec2fa60d5c565c6fccc8491283d0dd04"),
    24: (1485947, "9f4556266c09271fe9d7ae961838dc86", "8f5357da62cf365756794107b5bee66f0a76df9791f94417947664c178dade84"),
    53: (2168855, "297e083297bdf78a0226d7119983592c", "1e9af9bb96f35444c5a34698d92dd0a61a81170ec913929ac4c9825fc416b319"),
    55: (23279529, "4560d295bf1b5fc2f981ce3d37284b42-3", "00cc01a16fd969f7db7b3a4982fd5bdc336e4ca7bdd2db1876d4d77355dd992b"),
    57: (4833682, "0e95a1b050527c059293e347aa96aa4a", "e0f26e5a4929514d4019a7046798abaa66b1916c4335089f69143fe9e20e7630"),
    60: (663056, "1365cc8cb8752a21e67fff4b2d330308", "dbe34f5975aae3d45845bf995846955da1bb7fa44f63c1219f121446445290c8"),
    80: (11058752, "28c5a2f927d98414459777e95338be94-2", "69414a77fb2c27247432592e5cd44d8ce1133f8eda8bb4605224200fae44f05a"),
    85: (11922217, "580b0d32856c36cba29b059edab68337-2", "d12d2ab5f735be5068044ba1c1939b36fce7acfc4835da16eb50d17ddabc496a"),
    105: (3055827, "b24471c1e70407c2cf634263da3dcafa", "46de9865d8c0d75cf808da0f2a0b91684433d1d08cacb3703d3b3dc62ceb3c6f"),
    126: (7493166, "79fe44458506a1d427119d5dea1ff7a9", "d41b20ef55ea8f50273b1202183cc98123ef0cf3c617a10c474ebe497ee3c6c8"),
    127: (3201697, "6fa9a5bede906c0741e70624736474a1", "286867a22b2919e02999eb105fab64b648341db07c7ac896b114c752acd668a3"),
    129: (8969979, "7fb75795ae9c1e045063cf3708a7bc09-2", "ac27c751694b33e001d8a1f09b8f68ad921f73fd0a68d9f29030d4683f0227a6"),
    130: (8202175, "c9ab9c3f3f746425ee46646c69cf7d07", "7927a69be8558826156feb465558157f8e942e23d3491e948c7431b50b8494ef"),
    131: (1375209, "78e6e6dfbaefb4408320584f235ba766", "7d6eb5036acfe741d998c1195c91d2a9411acace476279a329f99b976ac9eb69"),
    133: (3576408, "9659c49d3d83d7c09ee1acabcdc33245", "2cefa48938910dcb26a6f4d69e6b70a42713ae4985b409124ebfb0295a4b464f"),
    153: (3231221, "9d191267ea847dc7558a20d901720fa7", "e3672163d3dca47903bc50d69cfeed3b7fb86390209a6f8ca2a0dbe67e354b5b"),
    182: (649510, "8dbd1d50e89c2374273d8bd0e6501edd", "5b2fa10dcf524366211008cc298d3b04ec9eac5b34c5c546881f30ed9fd71174"),
    184: (561087, "32ed8b3e8b7ef0d745d310719b0a0f9d", "8da000b703c71a593c845ca4ae21a42aca17f99ec387c4b10519ca57914f0de9"),
}


def check(data, part):
    size, _, digest = HOLDOUT[part]
    if len(data) != size or data[:4] != b"PAR1" or data[-4:] != b"PAR1":
        raise ValueError(f"Invalid Redset file {part}: {len(data)} bytes")
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {part}")
    return digest


def fetch(part, directory, offline, attempts):
    path = directory / f"{part}.parquet"
    if offline or path.exists():
        return check(path.read_bytes(), part)
    size, etag, _ = HOLDOUT[part]
    for attempt in range(attempts):
        try:
            data = subprocess.check_output([
                "curl", "-fsSL", "--proto", "=https", "--max-filesize", str(size),
                "--connect-timeout", "20", "--max-time", "150",
                "-H", f'If-Match: "{etag}"', BASE + path.name])
            check(data, part)
            break
        except (subprocess.CalledProcessError, ValueError):
            if attempt + 1 == attempts:
                raise
            time.sleep(2**attempt)
    with path.open("xb") as out:
        out.write(data)
    return check(path.read_bytes(), part)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path, default=Path("data/sql/provisioned"))
    parser.add_argument("--serverless", type=Path, default=Path("data/sql/serverless"))
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--holdout-only", action="store_true", help="fetch only new files")
    parser.add_argument("--check-only", action="store_true", help="offline, no downloads")
    parser.add_argument("-j", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--attempts", type=int, choices=range(1, 7), default=4)
    args = parser.parse_args()
    if args.holdout_only and not args.download_only:
        parser.error("--holdout-only requires --download-only")
    if args.serverless.resolve() == args.development.resolve():
        parser.error("Different directory per service required")
    files = []
    for split, root, parts in [("dev", args.development, redset.PARTS),
                               ("holdout", args.serverless, HOLDOUT)]:
        if split == "dev" and args.holdout_only:
            continue
        if not args.check_only:
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
        job = redset.fetch if split == "dev" else fetch
        with ThreadPoolExecutor(max_workers=args.j) as pool:
            jobs = {p: pool.submit(job, p, root, args.check_only, args.attempts) for p in parts}
            for part, task in jobs.items():
                digest = task.result() or parts[part][1]
                path = root / f"{part}.parquet"
                files.append((split, part, path, digest))
                print(f"{digest}  {path}", flush=True)
    if not args.download_only:
        prepare(files)


def convert(path, part):
    import pandas as pd
    from redcheck import COLUMNS, count_instance
    from sql_trace import DURATION, events

    # The audit uses an independent many-to-one join. Event construction
    # verifies the same totals using the stable time-ordered row indices.
    q = pd.read_parquet(path, columns=COLUMNS + DURATION)
    q["arrival_timestamp"] = pd.to_datetime(q.arrival_timestamp)
    audit, _ = count_instance(q, part)
    if (q[DURATION] < 0).any().any():
        raise ValueError(f"Negative duration in {path}")
    trace, partial = events(q, SimpleNamespace(**audit))
    if trace.empty:
        raise ValueError(f"No non-aborted requests in {path}")
    audit.update(requests=len(trace), cached=int(trace.cached.sum()),
                 ready=int(trace.ready.sum()), partial_duration=partial)
    for col in DURATION:
        audit["missing_" + col] = int(q.loc[q.was_aborted.eq(0), col].isna().sum())
    assert 0 <= audit["ready"] <= audit["valid"] <= audit["cached"] <= audit["was_cached"]
    return audit, trace


def prepare(files):
    import pandas as pd
    checks = Path("checks")
    checks.mkdir(exist_ok=True)
    results = Path("results")
    results.mkdir(exist_ok=True)
    audit = []
    # Explicit manifest prevents stale traces, including the other service's
    # partition 105, from entering an experiment via directory globbing.
    rows = []
    for split, part, path, digest in files:
        event_id = (1000 if split == "dev" else 2000) + part
        stats, trace = convert(path, part)
        trace.to_csv(checks / f"sql_{event_id}.csv", index=False)
        audit.append(dict(split=split, **stats, file_bytes=path.stat().st_size, sha256=digest))
        rows.append(dict(split=split, instance_id=part, event_id=event_id,
                         **{k: stats[k] for k in ("requests", "cached", "valid", "ready")}))
        print(split, part, "requests", stats["requests"], "valid", stats["valid"],
              "ready", stats["ready"], "partial_duration", stats["partial_duration"], flush=True)
    assert len(rows) == len(redset.PARTS) + len(HOLDOUT)
    table = pd.DataFrame(audit)
    table.to_csv(results / "sql_audit.csv", index=False)
    pd.DataFrame(rows).to_csv(checks / "sql_manifest.csv", index=False)
    print(table.groupby("split")[["queries", "requests", "was_aborted", "cached",
                                 "valid", "ready", "valid_sources", "cross_day"]].sum().to_string())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    os.umask(0o077)
    main()
