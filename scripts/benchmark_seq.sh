#!/bin/sh
# Run from the repository root. Keep each run separate from make verify.
set -eu
out=${1:-build/benchmark}
mkdir -p "$out"
run() {
    ./build/sequential data/dataset.csv "$out/current" "$1" > "$out/last.csv"
}
run 5
cp "$out/current/clusters.csv" "$out/clusters.csv"
cp "$out/current/assignments.csv" "$out/reference.csv"
head -1 "$out/last.csv" > "$out/times.csv"
for i in 1 2 3 4 5; do
    run 5
    cmp "$out/reference.csv" "$out/current/assignments.csv"
    cmp "$out/clusters.csv" "$out/current/clusters.csv"
    tail -1 "$out/last.csv" >> "$out/times.csv"
done
head -1 "$out/last.csv" > "$out/k_sweep.csv"
for k in 1 2 3 4 5 6 7 8 9 10; do
    run "$k"
    tail -1 "$out/last.csv" >> "$out/k_sweep.csv"
done
cat "$out/times.csv"
