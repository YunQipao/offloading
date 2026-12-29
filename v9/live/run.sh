#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
dest=${1:-tmp/test}
first=${2:-30750}
runs=${3:-1}
slots=${4:-20}
mkdir -p "$dest" tmp
if test -e "$dest/trials.csv"; then echo 'choose a fresh directory' >&2; exit 1; fi
gzip -cd ../../v7/results/{Main,Budget,Transfer}_scores.csv.gz >tmp/corpus
g++ -O3 -std=c++17 -I../src stream.cpp -o tmp/stream -lbz2 -lz
sha256sum tmp/corpus stream.cpp runtime.hpp machine.hpp ../src/{api,policy}.hpp run.sh >"$dest/inputs.sha256"
{ cat /sys/fs/cgroup/cpu.max; g++ --version | head -n1; grep -m1 "^model name" /proc/cpuinfo; echo "CPU affinity from core ${FIRST_CORE:-0}"; } >"$dest/environment.txt"
date --utc --iso-8601=seconds >"$dest/timing.txt"
cat /sys/fs/cgroup/cpu.stat >>"$dest/timing.txt"
tmp/stream tmp/corpus "$first" "$runs" "$dest" "$slots"
date --utc --iso-8601=seconds >>"$dest/timing.txt"
cat /sys/fs/cgroup/cpu.stat >>"$dest/timing.txt"
sha256sum -c "$dest/inputs.sha256"
