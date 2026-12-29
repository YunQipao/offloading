#!/usr/bin/env bash
# Run from v9 of a complete checkout. No retraining or hardware timing required.
set -euo pipefail
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
if test -n "${PYTHONOPTIMIZE:-}"; then echo "Enable assertions for verification";exit 1;fi
sha256sum -c --quiet SHA256SUMS
mkdir -p runs bin
python3 src/build.py
PYTHONPATH=src python3 -c 'import second;second.build()'
g++ -std=c++17 -O3 -Ibin/second -Isrc tests/conditional.cpp -o bin/oracle
bin/oracle > runs/oracle.csv
cmp results/conditional.csv runs/oracle.csv
python3 src/analyze.py
python3 tests/summary.py
( cd paper && python3 audit.py --scores )
( cd live
  python3 verify.py results
  python3 test_audit.py results
  python3 extension.py verify
  python3 intervals.py results extension --check
  python3 sensitivity.py verify
  python3 soak.py verify
)
( cd ../v8 && python3 src/build8.py )
( cd dgma && bash parity.sh && python3 analyze.py )
sha256sum -c --quiet SHA256SUMS
echo "PASS v9 archive, build, oracle, simulated panels, manuscript scores, live traces and DGMA."
