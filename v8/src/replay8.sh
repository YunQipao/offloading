#!/usr/bin/env bash
# Run from v8/ in a fresh *copy*. Full replay replaces generated score tables.
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p results runs bin
python -B src/build8.py bench8 scale4 scale20 scale32 exact_test amadeo_test amafull_test dgma_test
bin/dgma_test
python -B src/dgma/verify.py
bin/amadeo_test >results/amadeo_native.csv
bin/amafull_test >results/amadeo_full.csv
bin/exact_test >results/exact.csv
bin/bench8 runs/regression 9600 burst 10 3600 24 100 -1 100 0 5 0 0 pace switch merge off he zhu
cp runs/regression/scores_burst_10_3600_9600.csv results/regression.csv
JOBS=${JOBS:-8} python -Bu src/launch8.py pilot main cpu parts load reuse scale sensitivity time
python -B src/analyze8.py
bash src/memory8.sh
JOBS=4 python -B followup/run.py --run
(cd quota && sh run.sh && python3 -B verify.py)
(cd overload && python3 -B run.py && python3 -B regression.py && python3 -B analyze.py)
# See robust/README.md for the transport experiment and live/README.md for workloads.
(cd robust && python3 -B build.py && python3 -B run.py && python3 -B analyze.py)
