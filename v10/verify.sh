#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
test -z "${PYTHONOPTIMIZE:-}"
sha256sum --quiet -c SHA256SUMS
python3 src/build.py
python3 src/replay.py
python3 live/build.py
python3 cross/multi.py
python3 src/analyze.py
python3 paper/audit.py --scores
sha256sum --quiet -c SHA256SUMS
echo 'PASS v10 sources, simulation, live and relay traces, and manuscript tables'
