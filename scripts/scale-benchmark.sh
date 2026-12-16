#!/usr/bin/env bash
# Measure build time, time per step and peak RSS of large models at 1 and N threads.
# Usage: scripts/scale-benchmark.sh [threads] > docs/scale.jsonl
set -euo pipefail
threads=${1:-$(nproc)}
cargo build -q --release --locked -p abmseed-models --features parallel --example scale
for model in voter ising random-walk exchange schelling; do
  for side in 1024 2048 4096 8192; do
    steps=$(( side >= 8192 ? 3 : 10 ))
    for t in 1 "$threads"; do
      RAYON_NUM_THREADS=$t ./target/release/examples/scale "$model" "$side" "$steps"
    done
  done
done
