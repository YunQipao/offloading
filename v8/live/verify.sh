#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test -f ../bin/include/controller.hpp || (cd .. && python3 -B src/build8.py)
mkdir -p tmp
gzip -cd ../../v7/results/{Main,Budget,Transfer}_scores.csv.gz >tmp/corpus
python3 -B repeat.py prepare
scratch=$(mktemp -d tmp/check.XXXXXXXX)
for stage in results repeated; do
    if command -v sha256sum >/dev/null; then
        sha256sum -c "$stage/inputs.sha256"
    else
        shasum -a 256 -c "$stage/inputs.sha256"
    fi
    cp -R "$stage" "$scratch/"
    if [[ "$stage" == results ]]; then
        python3 -B analyze.py "$scratch/$stage"
    else
        python3 -B repeat.py analyze "$scratch/$stage"
    fi
    for output in levels.csv paired.csv; do
        cmp "$stage/$output" "$scratch/$stage/$output"
    done
done
echo 'Live tables and input fingerprints match.'
