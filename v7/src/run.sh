#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
P="${PYTHON:-python3}"
for suite in Pilot Main Budget Transfer; do
    if test -e "runs/$suite"; then echo "Run in a fresh checkout to preserve saved results." >&2; exit 1; fi
done
"$P" -B src/build7.py bench he_test zhu_test link_test
bin/he_test
bin/zhu_test
bin/link_test
"$P" -B tests/test_audit.py
for suite in Pilot Main Budget Transfer; do
    "$P" -B src/launch7.py "$suite"
done
"$P" -B src/verify7.py --private
"$P" -B src/analyze7.py
