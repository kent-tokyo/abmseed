#!/usr/bin/env bash
# Builds the proofs and checks that no theorem uses `sorry` or an unexpected axiom.
set -euo pipefail
cd "$(dirname "$0")"
lake build
out=$(lake env lean CheckAxioms.lean)
echo "$out"
if grep -E "sorry" <<<"$out" >/dev/null; then
  echo "error: a theorem depends on sorry" >&2
  exit 1
fi
extra=$(grep -oE "\[[^]]*\]" <<<"$out" | tr -d '[]' | tr ',' '\n' | sed 's/^ *//; s/ *$//' \
  | grep -vE '^(propext|Classical\.choice|Quot\.sound)?$' || true)
if [ -n "$extra" ]; then
  echo "error: unexpected axioms: $extra" >&2
  exit 1
fi
if grep -rnE "\bsorry\b|^\s*axiom\b" Abmseed >/dev/null; then
  echo "error: sorry or axiom in Abmseed/" >&2
  exit 1
fi
echo "ok: $(grep -c "axioms" <<<"$out") theorems checked"
