#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mkdir -p checks results runs
P="${PYTHON:-python}"
"$P" -B src/build6.py dual_test guard_test link_test guard6 joint fire sql
bin/dual_test
bin/guard_test
bin/link_test
"$P" -B src/launch6.py Guard
"$P" -B src/audit6.py Guard
"$P" -B src/launch6.py Joint
"$P" -B src/audit6.py Joint
bin/fire
bin/sql
echo PANELS_COMPLETE
