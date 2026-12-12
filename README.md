# abmseed

English · [日本語](README_ja.md)

abmseed is a Rust library for agent-based models of economic and social systems. Write a model in Rust and run the same simulation natively, in WebAssembly, or from Python. The API is under development. Evaluation builds are available through GitHub Actions.

On macOS arm64, abmseed ran a 256×256 Schelling segregation model for 100 steps in 23.3 ms, compared with 299.8 ms for krABMaga 0.6.2. Both timings are medians from serial runs. The two implementations used the same synchronous update rules, and the grid and each agent's position matched at every step. [Benchmark setup and raw data](docs/measurements.md)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256
```

## Run an experiment

Use a stable Rust toolchain that supports Edition 2024. The Rust core and models can run on their own.

```sh
cargo test --locked
cargo run --release --locked -p abmseed-models --features parallel --example paired > paired.json
```

The paired experiment runs the Schelling model for 100 steps at satisfaction thresholds of 30% and 40%, using the same 100 initial grids in both conditions. The output includes the difference for each pair, the mean difference, a 95% interval based on 1,000 bootstrap resamples of whole pairs, and the first agent whose decision diverged in the pair with the largest absolute difference. Seeds are stored as decimal strings to preserve precision in JSON.

```rust
use abmseed_models::{Model, Schelling};

fn main() -> Result<(), &'static str> {
    let mut town = Schelling::new(256, 256, 80, 30, 17)?;
    let first = town.first_divergence(40, 100)?;
    println!("{first:?}");
    println!("{:?}", town.run(100));
    Ok(())
}
```

The grid wraps in both directions. Each resident looks at the occupied cells among its eight neighbors. If the share of neighbors in the same group falls below the threshold, the resident picks a cell that was vacant at the start of the step. When several residents pick the same cell, a random draw selects one to move. Residents without neighbors stay put and are excluded from the average share. Occupancy is an integer percentage, and the resident count is rounded down. The grid is a row-major byte array with `0` for vacant cells and `1` and `2` for the two groups.

## Rust API

| Package | Main features |
| --- | --- |
| abmseed | `Model` for custom models, order-preserving `sweep`, `paired_interval`, grids, random sampling, and event scheduling |
| abmseed-models | `Schelling`, `Exchange`, `Market`, and `compare` |
| abmseed-py | Python extension built with PyO3 |
| abmseed-wasm | ES module, type declarations, and an optional browser demo |

In a synchronous model, implement `Model::step` to advance the state and `observe` to return statistics. Use `Schedule<T>` for discrete events. The queue orders events by ascending time, ascending numeric priority, and insertion order. Use each `Ticket` with the queue that issued it.

With the `parallel` feature enabled, `sweep` runs independent trials concurrently. In the Schelling model, `set_parallel(true)` parallelizes the computation of individual agents' proposed moves. Set the thread count with `RAYON_NUM_THREADS`. Random draws are keyed by purpose and agent ID, so changing the order of execution leaves those draws unchanged.

## Python

Use Python 3.10 or later and maturin. Install the wheel in a virtual environment.

```sh
maturin build --locked --release --manifest-path crates/abmseed-py/Cargo.toml
python -m pip install target/wheels/*.whl
```

```python
import abmseed as ab

town = ab.Schelling(256, 256, 80, 30, 17)
print(town.first_divergence(40, 100))
print(town.step(100))
grid = town.snapshot()
print(ab.compare(256, 256, 80, [30, 40], list(range(100)), 100)["mean_and_ci95"])
print(ab.exchange(1000, 1, 17, 100))
print(ab.market(100, 500, 17, 1000))
```

With NumPy imported as `np`, use `np.frombuffer(grid, dtype=np.uint8).reshape(256, 256)` to view the grid as a read-only array. Call `.copy()` for a writable array. To limit memory use during paired experiments, set `RAYON_NUM_THREADS=1` before starting Python or Rust to run one trial at a time.

## Browser and WebAssembly

```sh
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.125 --locked
./scripts/web.sh
npm pack ./target/web --pack-destination target
```

`target/abmseed-demo.html` is a standalone demo with embedded WebAssembly. To serve the split demo over HTTP, use the entire `target/demo/` directory. For library use, import the ES module in `target/web/`.

```js
import init, { Schelling } from "./abmseed.js";
await init();
const town = new Schelling(256, 256, 80, 30, 17n);
console.log(JSON.parse(town.step(100)));
const cells = town.snapshot();
town.free();
```

Seeds are `BigInt` values and grids are `Uint8Array` values. The WebAssembly build runs on one thread. For long browser simulations, keep each call short. For example, call `step(10)` and yield to the browser with `await new Promise(requestAnimationFrame)` before the next call. Python and WebAssembly can configure the built-in models. To expose a custom model, add it to the relevant bindings and rebuild them.

## Try an evaluation build

Open the successful [GitHub Actions run](https://github.com/kent-tokyo/abmseed/actions/workflows/ci.yml) for the commit you want to try. Download and extract `abmseed-macos-latest` for macOS arm64 or `abmseed-ubuntu-24.04` for Linux x86_64. The wheel supports Python 3.10 or later.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps ./wheels/abmseed-*.whl
.venv/bin/python -c 'import abmseed; print(abmseed.Schelling(19, 13, 80, 45, 17).step(1))'
npm install ./abmseed-wasm-0.1.0.tgz
```

Open `abmseed-demo.html` directly in your browser. To try the Rust API, check out the commit that produced the artifacts and run `cargo test --locked`.

## Verification and project status

```sh
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-features --all-targets --locked -- -D warnings
cargo run --locked -q -p abmseed-models --example reference > target/reference.json
python tests/python_smoke.py
node tests/wasm_smoke.mjs
```

The last two commands check the built wheel and WebAssembly module against the Rust reference output. Rust implements the models, experiments, and browser grid rendering. Python and JavaScript are used in examples, tests, and generated bindings.

- [Competitive evaluation and 12-week roadmap (Japanese)](docs/competitive-roadmap.md)
- [Benchmark setup and verification results (Japanese)](docs/measurements.md)
- [Original development plan (Japanese)](docs/abm-plan.md). Its API examples describe proposed designs. Use this README for current API calls.

## Continuous-space flocking prototype

`abmseed_models::Flock` models cohesion, alignment, and separation on a two-dimensional periodic domain with synchronous updates. A grid-based spatial index finds nearby agents.

```python
import abmseed
flock = abmseed.Flock(10., 8., 3., 1., 2., 0.1,
                      [(9.95, 1., 1., 0.), (0.2, 1., 0.5, 0.)])
print(flock.neighbors(0))
print(flock.step(10))
print(flock.snapshot())
```

The arguments are width, height, neighborhood radius, separation radius, maximum speed, time step, and the agents' `(x, y, vx, vy)` values. Agents are points, and separation adjusts their velocity when they get close. The prototype lacks collision resolution, obstacles, exits, and evacuation behavior. It has yet to be validated for assessing crowd safety or evacuation times.

## Paired comparisons and replay

Rust's `compare_models` runs two conditions of any `Model` with matching seeds. The [wealth exchange example](crates/abmseed-models/examples/exchange_comparison.rs) varies its transfer rules. Repeated seeds remain separate observations. Missing or non-finite differences are excluded from the interval calculation.

You can record and replay a Schelling experiment.

```python
import abmseed
record = abmseed.create_record(256, 256, 80, [30, 40], 75, 100)
result = abmseed.replay_record(record)
print(result["first_decision"])
print(result["first_movement"])
share_a = result["baseline"]["same_neighbor_share"]
share_b = result["treatment"]["same_neighbor_share"]
print(share_b - share_a if share_a is not None and share_b is not None else None)
```

An experiment record stores the format and engine versions, random number scheme, update method, and FNV-1a fingerprint of the initial grid. The fingerprint provides a non-cryptographic reproducibility check. The decision and movement traces locate the first observed differences.

The independent Cargo project in `examples/external_model` defines its own model. Run `cargo run --manifest-path examples/external_model/Cargo.toml` to compute the change in the Gini coefficient and its 95% interval when the transfer rule changes. The example preserves repeated seeds and reports how many pairs have missing observations.

## Crowd model with obstacles

`Crowd` represents pedestrians as circles that follow a sequence of waypoints. The model records the exit time when a pedestrian reaches the last waypoint. At initialization, it rejects routes that intersect obstacles in the rectangular walking area. During the simulation, it blocks moves that would overlap another pedestrian.

```python
import json
from pathlib import Path
import abmseed

scenario = json.loads(Path("tests/crowd.json").read_text())
crowd = abmseed.Crowd(json.dumps(scenario["config"]), json.dumps(scenario["people"]))
print(crowd.step(20))
print(crowd.snapshot())
```

In WebAssembly, create the same scenario with `new Crowd(configJson, peopleJson)`. Its `step` and `snapshot` methods return JSON strings. In Rust, pass a `CrowdConfig` and a `Vec<Pedestrian>` to `abmseed_models::Crowd::new`.

Supply the waypoints yourself. The model tests clearance around obstacles using expanded rectangles. Collision checks consider every pedestrian, and pedestrians may get stuck in congested areas. Using this model to predict evacuation times in real buildings requires further validation.

The Rust Schelling example can save an experiment record to a file and replay it.

```sh
cargo run --release --locked -q -p abmseed-models --example replay -- create 75 > experiment.json
cargo run --release --locked -q -p abmseed-models --example replay -- run < experiment.json
```

The external model example also shows how to bind a custom Rust model to Python and WebAssembly. After installing maturin in a virtual environment and setting up the WebAssembly toolchain, run `./examples/external_model/verify-bindings.sh` to compare the final balances after 100 steps and the event processing order across all three environments.

## License

Choose either the [MIT License](LICENSE-MIT) or the [Apache License, Version 2.0](LICENSE-APACHE).
