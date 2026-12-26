#!/usr/bin/env bash
# Checks that the committed test vectors match formal/Vectors.lean.
# With --write, regenerates them.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
lake exe vectors "$tmp"
for crate in core market models; do
  committed=../crates/abmseed-$crate/tests/lean_vectors.txt
  if [ "${1:-}" = --write ]; then
    cp "$tmp/$crate.txt" "$committed"
  elif ! diff -q "$committed" "$tmp/$crate.txt"; then
    echo "error: $committed is stale; run formal/check-vectors.sh --write" >&2
    exit 1
  fi
done
echo "ok: test vectors are up to date"
