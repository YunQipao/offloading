"""Select a disjoint second 2012 panel from UCI Bike Sharing, CC BY 4.0.
H. Fanaee-T (2013). https://doi.org/10.24432/C5W894
Usage: python3 -B src/holdout.py bike.zip data/new.csv
"""
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from external import BASE, N, SEED0, records

FIRST_SHA = "769537a4ee36abcdebcf5e64f2e22a5e8ff686b286d97dd94eb8c101ca306046"
SECOND_SEED = 7300


def midpoint(days):
    return [days[(2 * i + 1) * len(days) // (2 * N)] for i in range(N)]


def encode(days, seed, daily, profiles):
    fp = StringIO(newline="")
    w = csv.writer(fp, lineterminator="\n")
    w.writerow(["seed", "date", "workday", *(f"h{h}" for h in range(24))])
    for i, d in enumerate(days):
        w.writerow([seed + i, d, daily[d][1], *(profiles[d][h] for h in range(24))])
    return fp.getvalue().encode("utf-8")


def prepare(src, target):
    if not __debug__:
        raise RuntimeError("Run without -O to preserve data checks")
    profiles, baseline = {}, []
    with ZipFile(src) as z:
        daily = {x["dteday"]: (int(x["cnt"]), int(x["workingday"]))
                 for x in records(z, "day.csv")}
        for x in records(z, "hour.csv"):
            d, h, n = x["dteday"], int(x["hr"]), int(x["cnt"])
            hours = profiles.setdefault(d, {})
            assert 0 <= h < 24 and h not in hours
            assert n == int(x["casual"]) + int(x["registered"]) and n >= 0
            assert int(x["workingday"]) == daily[d][1]
            hours[h] = n
            if date.fromisoformat(d).year == 2011:
                baseline.append(n)
    assert len(profiles) == len(daily) == 731
    assert all(sum(hh.values()) == daily[d][0] for d, hh in profiles.items())
    assert len(baseline) == 8645 and abs(sum(baseline) / len(baseline) - BASE) < 1e-10
    dates = sorted(d for d, hh in profiles.items() if d.startswith("2012-") and len(hh) == 24)
    assert len(dates) == 350
    original = midpoint(dates)
    assert sha256(encode(original, SEED0, daily, profiles)).hexdigest() == FIRST_SHA
    excluded = set(original)
    remaining = [d for d in dates if d not in excluded]
    assert len(remaining) == 320
    selected = midpoint(remaining)
    assert len(set(selected)) == N == len(excluded) == 30
    assert excluded.isdisjoint(selected)
    assert len({d[:7] for d in selected}) == 12
    assert all(abs(dates.index(b) - dates.index(a)) == 1 for a, b in zip(original, selected))
    data = encode(selected, SECOND_SEED, daily, profiles)
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("xb") as f:
        f.write(data)
    values = [v for d in selected for v in profiles[d].values()]
    workdays = sum(daily[d][1] for d in selected)
    print(json.dumps(dict(hours_2011=len(baseline), mean_2011=BASE, eligible_2012=len(dates),
                          excluded_csv_sha256=FIRST_SHA, remaining=len(remaining), days=N,
                          overlapping_dates=len(set(selected) & excluded), distinct_months=12,
                          first_date=selected[0], last_date=selected[-1],
                          workdays=workdays, nonworkdays=N-workdays,
                          selected_min=min(values), selected_max=max(values),
                          selected_mean=sum(values) / len(values),
                          days_csv_sha256=sha256(data).hexdigest()), indent=2))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
