#!/usr/bin/env bash
# Model-checks formal/tla with TLC. Needs Java 11 or later.
# TLA2TOOLS may point to an existing tla2tools.jar.
set -euo pipefail
cd "$(dirname "$0")/tla"
version=1.7.4
sha256=936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
jar=${TLA2TOOLS:-$tmp/tla2tools.jar}
if [ ! -f "$jar" ]; then
  curl -sSfL -o "$jar" "https://github.com/tlaplus/tlaplus/releases/download/v$version/tla2tools.jar"
fi
echo "$sha256  $jar" | sha256sum --check --quiet

# run MODULE CONFIG EXPECTED_EXIT: 0 passes, 12 is a broken invariant,
# 13 a broken temporal property.
run() {
  local status=0
  java -XX:+UseParallelGC -cp "$jar" tlc2.TLC -workers auto -metadir "$tmp/states-$2" \
    -config "$2.cfg" "$1" >"$tmp/$2.log" 2>&1 || status=$?
  if [ "$status" != "$3" ]; then
    cat "$tmp/$2.log"
    echo "error: $2 exited $status, expected $3" >&2
    exit 1
  fi
  echo "ok: $2 (exit $status, $(grep -oE '[0-9,]+ distinct states found' "$tmp/$2.log" | tail -1))"
}

run Release Release 0
# The workflows before the fixes: the model must still find each fault.
run Release Release_old_checksums 12
run Release Release_old_retry 13
# Re-running only the failed jobs must finish too. It could not while the
# PyPI job did not wait for pypi.yml.
run Release Release_rerun_only 0
run Release Release_no_wait 13
run EventQueue EventQueue 0
# A sold listing left on the market, or an expired one not returned, is found.
run Ledger Ledger 0
run Ledger Ledger_keep_sold 12
run Ledger Ledger_drop_expired 12
