#!/usr/bin/env bash
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p runs/dgma results
g++ -std=c++17 -O3 -shared -fPIC ../../v8/src/dgma/env.cpp -o runs/dgma/env.so
python3 -Bu verify_actor.py
bash parity.sh > results/parity.txt
