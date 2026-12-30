#!/bin/bash
set -euo pipefail
mkdir -p bin results
gzip -cd ../v7/results/{Main,Budget,Transfer}_scores.csv.gz >bin/corpus
python3 -B live/build.py
run_panel(){
    d=results/$1
    mkdir "$d"
    { date -u;cat /sys/fs/cgroup/cpu.stat; } >"$d/clock"
    bin/runtime bin/corpus "$2" "$3" "$d" "$4"
    { date -u;cat /sys/fs/cgroup/cpu.stat; } >>"$d/clock"
}
run_panel pilot 41000 1 20
run_panel measured 41200 20 30
run_panel sustained 41300 1 1500
