#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v sha256sum >/dev/null; then
  sha256sum -c SHA256SUMS
else
  shasum -a 256 -c SHA256SUMS
fi
mkdir -p bin
python3 -B src/sim.py
python3 -B src/test.py
python3 -B src/report.py
python3 -B paper/audit.py
