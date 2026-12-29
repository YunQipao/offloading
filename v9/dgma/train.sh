#!/usr/bin/env bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p runs/dgma models results/training
g++ -std=c++17 -O3 -shared -fPIC ../../v8/src/dgma/env.cpp -o runs/dgma/env.so
pids=()
for seed in 50101 50102 50103; do
    python3 -Bu train9.py "$seed" > "runs/$seed.log" 2>&1 &
    pids+=($!)
done
printf '%s\n' "${pids[@]}" > runs/train.pids
for p in "${pids[@]}"; do wait "$p"; done
python3 -B select.py
