"""Build the private Shenzhen replay input from an authorized guang.csv.

Usage: python3 -B src/prepare_trace.py guang.csv /private/path/trace.npz
The first argument may be '-' to read the CSV from standard input.
"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from threadpoolctl import threadpool_limits

CSV_SHA256 = "9deebec5927ac6c08bf5baa600b79ef77c2990569fe4c3f808767a7658c00183"
PROTOCOL = Path(__file__).resolve().parents[1] / "protocol.json"
SHAPES = {"sec": ((200857,), "<i4"), "site": ((200857,), "<i2"),
          "homes": ((20, 5), "<i8"), "catalog": ((20, 25), "<i4")}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(raw):
    if digest(raw) != CSV_SHA256:
        raise ValueError("Unexpected guang.csv SHA-256. Use the unmodified research release.")
    data = pd.read_csv(io.BytesIO(raw))
    if list(data.columns) != ["id", "lat", "lon", "time", "speed"] or len(data) != 1155653:
        raise ValueError("Unexpected input schema")
    # The source release labels the longitude values 'lat' and latitude 'lon'.
    data = data.rename(columns={"lat": "longitude", "lon": "latitude"})
    stamps = pd.to_datetime(data.time, utc=True, errors="coerce")
    data["sec"] = (stamps - stamps.min().normalize()).dt.total_seconds()
    data = data.dropna(subset=["sec", "id", "longitude", "latitude"]).drop_duplicates()
    data = data.drop_duplicates(["id", "sec"]).sort_values("sec", kind="stable")
    if len(data) != 1155477:
        raise ValueError("Unexpected unique vehicle/second count")
    x = np.radians(data.longitude - 114.06) * 6371000 * math.cos(math.radians(22.54))
    y = np.radians(data.latitude - 22.54) * 6371000
    inside = (x >= -2500) & (x < 2500) & (y >= -2500) & (y < 2500)
    data = data.loc[inside].copy()
    xy = np.stack([x[inside], y[inside]], axis=1)
    ij = np.floor((xy + 2500) / 100).astype(int)
    data["grid"] = ij[:, 0] * 50 + ij[:, 1]
    data["sec"] = data.sec.astype(np.int32)
    if len(data) != 200857 or data.id.nunique() != 654 or data.sec.nunique() != 75366:
        raise ValueError("Unexpected region counts")
    with threadpool_limits(limits=1):
        model = KMeans(n_clusters=20, random_state=42, n_init=10).fit(xy)
    data["cluster"] = model.labels_
    c = model.cluster_centers_
    nearest = np.argsort(((c[:, None, :] - c[None, :, :]) ** 2).sum(-1), axis=1)
    catalog = [data[data.cluster == j].grid.value_counts().head(25).index.tolist()
               for j in range(20)]
    return dict(sec=data.sec.to_numpy(), site=data.cluster.to_numpy(dtype=np.int16),
                homes=nearest[:, :5], catalog=np.array(catalog, dtype=np.int32))


def verify(arrays):
    if list(arrays) != list(SHAPES):
        raise ValueError("Unexpected array names or order")
    for k, (shape, dtype) in SHAPES.items():
        if arrays[k].shape != shape or arrays[k].dtype.str != dtype:
            raise ValueError(f"Unexpected shape or dtype for {k}")
    hashes = {k: digest(x.tobytes(order="C")) for k, x in arrays.items()}
    buffer = io.BytesIO()
    np.savez_compressed(buffer, **arrays)
    encoded = buffer.getvalue()
    actual = digest(encoded)
    print(json.dumps({"trace_sha256": actual, "array_sha256": hashes}, indent=2))
    if actual != json.loads(PROTOCOL.read_text())["trace_sha256"]:
        raise ValueError("Unexpected trace.npz digest. Check array digests, library versions and zlib.")
    return encoded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="guang.csv or '-' for standard input")
    parser.add_argument("target", type=Path, help="new private file, e.g. ../input/trace.npz")
    args = parser.parse_args()
    if args.target.exists():
        raise FileExistsError(args.target)
    raw = sys.stdin.buffer.read() if args.source == "-" else Path(args.source).read_bytes()
    payload = verify(build(raw))
    args.target.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    fd = os.open(args.target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fp:
        fp.write(payload)


if __name__ == "__main__":
    main()
