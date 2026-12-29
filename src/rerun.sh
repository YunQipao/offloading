#!/usr/bin/env bash
# Reproduce the frozen arms with the event-driven extensions enabled.
set -eu
mkdir -p bin checks
CXX=${CXX:-g++}
PYTHON=${PYTHON:-python3}
for i in joint zhu he micro
do
  "$CXX" -std=c++17 -O3 "src/$i.cpp" -o "bin/$i"
done
if [ "${1:-all}" = all ]; then
  "$PYTHON" -B src/stage_a.py "${TRACE:-data/trace.npz}" runs/A "${JOBS:-6}"
  tags="H A4 B4 Zhu He X C HeC Y"
else
  tags="$*"
fi
for tag in $tags
do
  "$PYTHON" -Bu src/launch.py "$tag" -j "${JOBS:-6}" >"checks/$tag.log" 2>&1
  tail -1 "checks/$tag.log"
done
test ! -e runs/micro.csv
bin/micro > runs/micro.csv
