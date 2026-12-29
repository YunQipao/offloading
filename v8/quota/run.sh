#!/bin/sh
set -eu
cd "$(dirname "$0")"
while test -d ../runs/time && ! test -s ../results/time_audit.json; do sleep 4; done
python3 -B build.py
python3 -B run.py
