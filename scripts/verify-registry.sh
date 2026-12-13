#!/usr/bin/env bash
set -euo pipefail
version=${2:?version required}
root=$PWD
work=$(mktemp -d)
cd "$work"
case "$1" in
  pypi)
    python -m venv consumer
    consumer/bin/python -m pip install --only-binary=:all: "abmseed==$version"
    consumer/bin/python -c 'import abmseed, sys; assert abmseed.__version__ == sys.argv[1]; abmseed.self_check()' "$version"
    consumer/bin/python "$root/tests/research_smoke.py"
    ;;
  npm)
    npm install --ignore-scripts --no-audit --no-fund "abmseed-wasm@$version"
    cargo run --locked --manifest-path "$root/Cargo.toml" -q -p abmseed-models --example reference > reference.json
    cp "$root/tests/npm_package_smoke.mjs" verify.mjs
    ABMSEED_REFERENCE="$work/reference.json" ABMSEED_LICENSE_DIR="$root" node verify.mjs
    ;;
  crates)
    cargo new --vcs none consumer
    cd consumer
    for crate in abmseed-core abmseed abmseed-models abmseed-games; do
      cargo add "$crate@=$version"
    done
    echo 'fn main() { assert_eq!(abmseed_games::PRISONERS_DILEMMA[1], [0, 5]); }' > src/main.rs
    cargo run
    ;;
  *) exit 2 ;;
esac
