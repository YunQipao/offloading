#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -e runs/Guard || -e runs/Joint || -e runs/Extra || -e runs/Confirm || -e runs/Stress ]]; then
    echo "Use a fresh checkout to keep the earlier run." >&2
    exit 2
fi
test -s checks/sql_manifest.csv && test -s checks/fire.txt || { echo "Prepare both inputs first." >&2; exit 1; }
bash src/run6.sh
P="${PYTHON:-python}"
"$P" -B src/extend.py
"$P" -B src/confirm.py
"$P" -B src/stress.py
"$P" -B src/package6.py
"$P" -B src/analyze.py
