#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ -e runs/Cache || -e runs/Guard || -e runs/Hold || -e runs/Verify || -e runs/Real ]]; then
  echo "Use a fresh checkout for a new run." >&2
  exit 2
fi
mkdir -p checks runs/Real
python -B src/redset.py data/reddata --check-only
python -B src/build.py cache guard guard_test placement_test ci sql sql_extra
bin/placement_test
bin/guard_test
python -B src/launch.py -j "${JOBS:-6}"
bin/cache 6200 runs/Verify
python -B src/audit.py
python -B src/hold.py
python -B src/ci_trace.py
bin/ci
python -B src/redcheck.py
python -B src/sql_trace.py
bin/sql
bin/sql_extra
python -B src/windows.py
python -B src/real_check.py
python -B src/pack.py
python -B src/summarize.py
