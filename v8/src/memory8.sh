#!/usr/bin/env bash
# Start from a small shell to avoid carrying the pandas dispatcher's RSS peak.
set -euo pipefail
mkdir -p results runs/rss
{
  for method in pace eco greedy none edf amadeo he zhu dgma; do
    for seed in 12100 12101 12102; do
      for load in stream batch dense; do
        for bw in 5 100; do
          bin/bench8 runs/rss "$seed" "$load" "$bw" 3600 24 100 -1 100 0 5 0 0 "$method"
          cat "runs/rss/scores_${load}_${bw}_3600_${seed}.csv"
        done
      done
    done
  done
} | awk 'NR == 1 || $1 !~ /^seed,/' >results/standalone.csv
python -B - <<'PY'
import pandas as pd
a=pd.read_csv('results/standalone.csv',dtype={'hash':str,'flag_check':str})
b=pd.read_csv('results/main.csv.gz',dtype={'hash':str,'flag_check':str})
k=['env','seed','method']
assert len(a)==162 and not a.duplicated(k).any()
r=b.set_index(k).loc[a.set_index(k).index]
assert a.set_index(k).flag_check.equals(r.flag_check)
print(a.groupby('method').rss_kib.max())
PY
