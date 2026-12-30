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
g++ -O2 -std=c++17 -Ibin/sim -I../v9/src src/tests.cpp -o bin/tests
bin/tests
python3 -B src/analyze.py
python3 -B paper/audit.py
