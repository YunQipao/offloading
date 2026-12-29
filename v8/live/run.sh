#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
dest=${1:-results}
seed=${2:-29731}
runs=${3:-30}
mkdir -p "$dest" tmp
if test -e "$dest/trials.csv"; then echo 'choose a fresh directory' >&2; exit 1; fi
test -f ../bin/include/controller.hpp || (cd .. && python3 -B src/build8.py)
gzip -cd ../../v7/results/{Main,Budget,Transfer}_scores.csv.gz >tmp/corpus
g++ -std=c++17 -O3 -I../bin/include -I../src -I../../v7/src -I../../v6/src -I../../v5/src bench_live.cpp -o tmp/live -pthread -lbz2
{ head -n1 /sys/fs/cgroup/cpu.max; g++ --version | head -n1; grep -m1 "^model name" /proc/cpuinfo; } >"$dest/environment.txt"
sha256sum tmp/corpus bench_live.cpp ../src/{choice8,amadeo8}.hpp ../bin/include/{controller.hpp,kernel.hpp,group.inc} >"$dest/inputs.sha256"
tmp/live tmp/corpus "$seed" "$runs" "$dest"
if test -f analyze.py; then python3 -B analyze.py "$dest"; fi
