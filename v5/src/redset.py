"""Download or verify the eleven prespecified Amazon Redset provisioned clusters.

Only single-cluster files from the public bucket are accepted. A SHA mismatch
never silently replaces an existing file. See v5/docs/redset.md for attribution.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import subprocess
import time

BASE = "https://redshift-downloads.s3.amazonaws.com/redset/provisioned/parts/"
PARTS = {
    10: (5165858, "b15fd3afc3a1b2bdb64ed490d66b37bfc1c291443d3a81ae91b7b003ac6df065"),
    37: (6260996, "192d9dc06aec8ca0fd0051f551e0c909011d9869a2b815ab07cb5e7dc7ec193c"),
    66: (8757231, "012eda98dadb64c3cf2758ed54166fa7db82efd17efcdab8c3d7d0e391c5d442"),
    73: (9309060, "4c975b525a36ded622df8f695cf8ee2f8949a585a80b6c8187c3aed3c897dc7a"),
    101: (8462016, "1395b9c5bad39929239bb81316be5d9e72983092770bbe614f7c7087e84e5f2e"),
    104: (5521850, "d0b693ca1281a54969c621b39b4268b80bae7f90bed4e44d7274ba6fe0d9474f"),
    105: (5530617, "fb6421ea3209e0e80fdf47ae86fae844af50e767ca99091dab1004f2ab383296"),
    113: (5882063, "b458b6a02858ecd35406c859fd947132711f348f7d4c8aa7732dcd2e2331cfdd"),
    135: (5983466, "d558ec6585c7062823698abd9476136b10b782dccf6c8002574c492ab651005f"),
    139: (6735163, "adfbf46fa3223d35407a4b558ee6e01cd2421b8a705b98961e20aaf5769f8eab"),
    157: (9354347, "3d7c8725a377daf0b641f90ebe8058c502504a580dfcabf1606030790c8dd0ff"),
}


def verify(data, cluster):
    size, digest = PARTS[cluster]
    if len(data) != size or data[:4] != b"PAR1" or data[-4:] != b"PAR1":
        raise ValueError(f"{cluster}: expected Parquet with {size} bytes, received {len(data)}")
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{cluster}: different SHA-256")


def fetch(cluster, directory, check_only, attempts):
    path = directory / f"{cluster}.parquet"
    if check_only or path.exists():
        verify(path.read_bytes(), cluster)
        return
    # Validate each small file in memory before writing any bytes to disk.
    for attempt in range(attempts):
        try:
            data = subprocess.check_output([
                "curl", "--fail", "--silent", "--show-error", "--location",
                "--proto", "=https", "--connect-timeout", "20", "--max-time", "150",
                "--max-filesize", str(PARTS[cluster][0]), BASE + path.name,
            ])
            verify(data, cluster)
            break
        except (subprocess.CalledProcessError, ValueError):
            if attempt + 1 == attempts:
                raise
            time.sleep(2 ** attempt)
    with path.open("xb") as fp:
        fp.write(data)
    verify(path.read_bytes(), cluster)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="private directory with numbered Parquet files")
    parser.add_argument("--check-only", action="store_true", help="verify offline without network calls")
    parser.add_argument("-j", "--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--attempts", type=int, choices=range(1, 7), default=3)
    args = parser.parse_args()
    if not args.check_only:
        args.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        work = {i: pool.submit(fetch, i, args.directory, args.check_only, args.attempts) for i in PARTS}
        for i, job in work.items():
            job.result()
            print(f"{PARTS[i][1]}  {i}.parquet")
    print(f"Verified {len(PARTS)} clusters, {sum(v[0] for v in PARTS.values())} bytes")


if __name__ == "__main__":
    main()
