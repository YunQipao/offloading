#!/usr/bin/env bash
# Smoke test with synthetic, throw-away input. Run at the repository root.
set -eu
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
root="$PWD"
CXX=${CXX:-g++}
PYTHON=${PYTHON:-python3}
for name in joint micro zhu he
do
    "$CXX" -std=c++17 -O2 "src/$name.cpp" -o "$workdir/$name"
done
(
    cd "$workdir"
    "$PYTHON" - <<'PY'
import numpy as np
from pathlib import Path
d=Path('runs/A/private')
d.mkdir(parents=True)
rng=np.random.default_rng(1)
for z in [0,2]:
    a=np.zeros((5000,24),dtype='<i4')
    a[:,1]=rng.integers(0,20,5000)
    a[:,2]=rng.integers(0,5,5000)
    a[:,3]=rng.integers(6,11,5000)
    a[:,4:14]=np.argsort(z*np.log(np.arange(1,26))-rng.gumbel(size=(5000,25)),axis=1)[:,:10]
    a.tofile(d/f'a_6200_{z}.bin')
PY
    ./joint 6200 runs/A4 A
    ./joint 6200 runs/H H
    ./joint 6200 runs/B4 B 6
    ./he 6200 runs/He 6
    ./zhu 6200 runs/Zhu
    ./micro > micro.csv
    test "$(wc -l < micro.csv)" -eq 1001
    "$PYTHON" -B "$root/src/zhu_check.py" runs/Zhu --matched runs/A4 --count 1
    "$PYTHON" -B "$root/src/he_check.py" --matched runs/B4 --frames 6 --count 1
)
