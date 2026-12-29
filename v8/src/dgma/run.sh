#!/usr/bin/env bash
set -eu
mkdir -p runs/dgma
g++ -std=c++17 -O3 -shared -fPIC src/dgma/env.cpp -o runs/dgma/env.so
ids=()
for seed in 50101 50102 50103; do
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -Bu src/dgma/train.py "$seed" > "runs/dgma/$seed.log" 2>&1 &
  ids+=($!)
done
for i in "${ids[@]}"; do wait "$i"; done
python -B src/dgma/select_policy.py
