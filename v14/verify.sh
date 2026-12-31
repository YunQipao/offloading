#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
verify_files() {
  if command -v sha256sum >/dev/null; then sha256sum -c SHA256SUMS; else shasum -a 256 -c SHA256SUMS; fi
}
verify_files
mkdir -p bin
python3 -B src/sim.py
python3 -B src/test.py
python3 -B src/stats.py
python3 -B src/view.py
python3 -B paper/audit.py
verify_files
