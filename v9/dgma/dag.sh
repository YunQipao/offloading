#!/usr/bin/env bash
set -euo pipefail
mkdir -p runs results
${CXX:-g++} -std=c++17 -O3 -I../../v8/bin/include -I../../v8/src -I../../v7/src dag.cpp -o runs/dag
runs/dag
