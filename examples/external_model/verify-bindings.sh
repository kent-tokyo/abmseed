#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
project=examples/external_model
mkdir -p target/external-model-wasm
cargo run --manifest-path "$project/Cargo.toml" --locked --quiet
cargo run --manifest-path "$project/Cargo.toml" --locked --quiet -- --reference >target/external-model-reference.json
cargo run --manifest-path "$project/Cargo.toml" --locked --quiet -- --event-order >target/external-model-events.json
maturin build --manifest-path "$project/Cargo.toml" --locked --release -i python
python -m pip install --no-deps --force-reinstall "$project"/target/wheels/*.whl
cargo build --manifest-path "$project/Cargo.toml" --target wasm32-unknown-unknown --locked --release --features wasm --lib
wasm-bindgen --target nodejs --out-dir target/external-model-wasm "$project/target/wasm32-unknown-unknown/release/external_model_example.wasm"
python - <<'PY'
import json
from pathlib import Path
import external_model_example as model

expected = json.loads(Path("target/external-model-reference.json").read_text())
assert model.savings_balances(2**64-1, 2, 100) == expected
events = json.loads(Path("target/external-model-events.json").read_text())
assert model.scheduled_order() == events
print("External Python matches Rust")
PY
node <<'JS'
const { deepEqual } = require("node:assert/strict");
const expected = require("./target/external-model-reference.json");
const model = require("./target/external-model-wasm/external_model_example.js");
deepEqual([...model.savings_balances(2n**64n-1n, 2, 100)], expected);
deepEqual([...model.scheduled_order()], require("./target/external-model-events.json"));
console.log("External Wasm matches Rust");
JS
