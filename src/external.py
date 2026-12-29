"""Prepare independent 2012 daily profiles. Usage: python3 src/external.py FILE.zip days.csv

Source: H. Fanaee-T (2013), Bike Sharing, UCI Machine Learning Repository.
https://doi.org/10.24432/C5W894, CC BY 4.0. Only hourly aggregates are used.
"""
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

HASH = {
    "hour.csv": "e03de4ee4ef4dc376ac6e04bf829673c6269e8eba5c60fa121640fa2f829504f",
    "day.csv": "a6bcf826782d3c0fbfdcbeead17cd0884185a0dafe8ff10cd48a874ee7ba18be",
}
BASE = 143.79444765760556
SEED0 = 7200
N = 30


def records(z, name):
    data = z.read(name)
    if sha256(data).hexdigest() != HASH[name]:
        raise ValueError(f"Unexpected data version in {name}")
    return csv.DictReader(data.decode("ascii").splitlines())


def prepare(src, target):
    if not __debug__:
        raise RuntimeError("Run without -O to preserve data checks")
    profiles = {}
    baseline = []
    with ZipFile(src) as zipfile:
        daily = {x["dteday"]: (int(x["cnt"]), int(x["workingday"]))
                 for x in records(zipfile, "day.csv")}
        for x in records(zipfile, "hour.csv"):
            day, h, n = x["dteday"], int(x["hr"]), int(x["cnt"])
            hours = profiles.setdefault(day, {})
            assert 0 <= h < 24 and h not in hours
            assert n == int(x["casual"]) + int(x["registered"]) and n >= 0
            assert int(x["workingday"]) == daily[day][1]
            hours[h] = n
            if date.fromisoformat(day).year == 2011:
                baseline.append(n)
    assert len(profiles) == len(daily) == 731
    assert all(sum(counts.values()) == daily[d][0] for d, counts in profiles.items())
    assert len(baseline) == 8645 and abs(sum(baseline) / len(baseline) - BASE) < 1e-10
    dates = sorted(d for d, hh in profiles.items() if d.startswith("2012-") and len(hh) == 24)
    assert len(dates) == 350
    days = [dates[(2 * i + 1) * len(dates) // (2 * N)] for i in range(N)]
    assert len(set(days)) == N and len({d[:7] for d in days}) == 12
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("x", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["seed", "date", "workday", *(f"h{h}" for h in range(24))])
        for i, day in enumerate(days):
            writer.writerow([SEED0 + i, day, daily[day][1],
                             *(profiles[day][h] for h in range(24))])
    values = [v for d in days for v in profiles[d].values()]
    print(json.dumps(dict(hours_2011=len(baseline), mean_2011=BASE, eligible_2012=len(dates),
                          days=N, workdays=sum(daily[d][1] for d in days),
                          selected_min=min(values), selected_max=max(values),
                          selected_mean=sum(values) / len(values),
                          days_csv_sha256=sha256(target.read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
