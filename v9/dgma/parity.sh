#!/usr/bin/env bash
set -euo pipefail
mkdir -p runs
sed 's|src/dgma/oracle.bin|models/oracle.bin|' ../../v8/tests/dgma_test.cpp > runs/check.cpp
${CXX:-g++} -std=c++17 -O3 -I../../v8/bin/include -I../../v8/src -I../../v7/src runs/check.cpp -o runs/check
DGMA_WEIGHTS=models/actor.bin runs/check > runs/parity.log
head -1 runs/parity.log
