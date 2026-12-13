# abmseed

English · [日本語](README_ja.md)

abmseed is a Rust library for agent-based models of economic and social systems. Write a model in Rust and run the same simulation natively, in WebAssembly, or from Python. The API is still evolving. Build the packages from source using the instructions below.

On macOS arm64, abmseed ran a 256×256 Schelling segregation model for 100 steps in 23.3 ms, compared with 299.8 ms for krABMaga 0.6.2. Both timings are medians from serial runs. The two implementations used the same synchronous update rules, and the grid and each agent's position matched at every step. [Benchmark setup and raw data](docs/measurements.md)

Run commands from the repository root. Start with [Rust](#run-an-experiment), [Python](#python) or [WebAssembly](#browser-and-webassembly). See the [experiment guides](tools/experiment/README.md) for reproducible runs and the [documentation index](docs/README.md) for network analysis and benchmarks.

## Run an experiment

Use a stable Rust toolchain that supports Edition 2024. The Rust core and models can run on their own.

```sh
cargo test --locked
cargo run --release --locked -p abmseed-models --features parallel --example paired > paired.json
```

The paired experiment runs the Schelling model for 100 steps at satisfaction thresholds of 30% and 40%, using the same 100 initial grids in both conditions. The output includes the difference for each pair, the mean difference, a 95% interval based on 1,000 bootstrap resamples of whole pairs, and the first agent whose decision diverged in the pair with the largest absolute difference. Seeds are stored as decimal strings to preserve precision in JSON.

In `paired.json`, each `delta` is the final mean same-group neighbor share at 40% minus the share at 30%. For seeds 0–99, `experiment.mean_and_ci95` gives approximately `[0.07852, 0.07813, 0.07892]`, an increase of 7.85 percentage points (95% interval 7.81–7.89).

The largest absolute difference occurs at seed 75. At step 1, agent 4 has three same-group neighbors out of eight. That meets the 30% threshold but falls short of 40%.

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
| abmseed-core | Grids, continuous space, graphs, random sampling and event scheduling |
| abmseed | Re-exports core types and adds `Model`, `sweep`, parameter search and statistics |
| abmseed-models | `Schelling`, `Exchange`, `Market`, `Flock`, `Crowd` and paired Schelling comparisons |
| abmseed-py | Python extension built with PyO3 |
| abmseed-wasm | ES module, type declarations, and an optional browser demo |

In a synchronous model, implement `Model::step` to advance the state and `observe` to return statistics. Use `Schedule<T>` for discrete events. The queue orders events by ascending time, ascending numeric priority, and insertion order. Use each `Ticket` with the queue that issued it.

With the `parallel` feature enabled, `sweep` runs independent trials concurrently. In the Schelling model, `set_parallel(true)` parallelizes the computation of individual agents' proposed moves. Set the thread count with `RAYON_NUM_THREADS`. Random draws are keyed by purpose and agent ID, so changing the order of execution leaves those draws unchanged.

Run the synchronous network model with `cargo run -p abmseed --example network_diffusion`. It uses `Graph` neighbors and agent IDs to report the spread of information at each step as CSV.

See [graph traversal](docs/graph-traversal.md) for shortest paths and connected components in Python and WebAssembly.

## Python

Use Python 3.10 or later and maturin. Install the wheel in a virtual environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install 'maturin>=1.9,<2'
maturin build --locked --release --manifest-path crates/abmseed-py/Cargo.toml
python -m pip install target/wheels/*.whl
python -c "import abmseed; abmseed.self_check()"
```

```python
import abmseed as ab

town = ab.Schelling(256, 256, 80, 30, 17)
print(town.first_divergence(40, 100))
print(town.step(100))
grid = town.snapshot()
history = town.step_series(20)  # Statistics after each step
positions = town.agent_positions()  # Row-major cell positions indexed by agent ID
print(ab.compare(256, 256, 80, [30, 40], list(range(100)), 100)["mean_and_ci95"])
print(ab.schelling_sweep(100, 100, 80, [20, 40, 60], [17, 18], 100))
print(ab.bootstrap_mean([0.3, 0.4, 0.5], seed=17, confidence=0.95, resamples=1000))
print(ab.exchange(1000, 1, 17, 100))
print(ab.exchange_batch(1000, 1, [17, 18, 19], 100))
print(ab.market(100, 500, 17, 1000))
```

For a read-only NumPy array, install NumPy with `python -m pip install numpy` and call `town.snapshot_numpy()`. Its shape is `(height, width)`. Both `step` and `step_series` advance the model, so the history above covers steps 101–120.

`schelling_sweep` runs every threshold and seed combination. For each threshold, it returns `[threshold, [[seed_string, result], ...]]` in input order.

`exchange_batch` runs independent trials in parallel and returns `[seed_string, result]` pairs in seed input order. See the [event-driven market example](examples/python/event_market.py) for building events in Python and the [Python majority-grid example](examples/python/majority_grid.py) for a custom model on a periodic grid.

## Browser and WebAssembly

Use Rust with rustup and the matching wasm-bindgen CLI below. The final npm command creates an optional distribution archive.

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
const positions = town.agent_positions(); // Cell positions indexed by agent ID
town.free();
```

Seeds are `BigInt` values and grids are `Uint8Array` values. The WebAssembly build runs on one thread. For long browser simulations, keep each call short. For example, call `step(10)` and yield to the browser with `await new Promise(requestAnimationFrame)` before the next call. Python and WebAssembly can configure the built-in models.

See [the JavaScript majority-grid example](examples/web/majority_grid.mjs) for a custom model on a periodic grid.

## Paired comparisons and replay

Rust's `compare_models` runs two conditions of any `Model` with matching seeds. The [wealth exchange example](crates/abmseed-models/examples/exchange_comparison.rs) varies its transfer rules. Repeated seeds remain separate observations. Missing or non-finite differences are excluded from the interval calculation.

You can record and replay a Schelling experiment.

```python
import abmseed
record = abmseed.create_record(256, 256, 80, [30, 40], 75, 100)
result = abmseed.replay_record(record)
print(result["first_decision"], result["first_movement"])
```

An experiment record stores the format and engine versions, random number scheme, update method, and FNV-1a fingerprint of the initial grid. The fingerprint provides a non-cryptographic reproducibility check. The decision and movement traces locate the first observed differences.

To replay the same experiment from its initial conditions in Rust, run the following commands.

```sh
cargo run --release --locked -q -p abmseed-models --example replay -- create 75 > experiment.json
cargo run --release --locked -q -p abmseed-models --example replay -- run < experiment.json
```

## Resume a Schelling simulation

In Python, you can save a running Schelling model and resume it with the same version. The checkpoint includes agent IDs, the seed, the current step, and the number of moves in the previous step.

```python
import json
import abmseed

town = abmseed.Schelling(100, 100, 80, 40, 17)
town.step(50)
with open("checkpoint.json", "w") as f:
    json.dump(town.checkpoint(), f)
with open("checkpoint.json") as f:
    resumed = abmseed.Schelling.from_checkpoint(json.load(f))
print(resumed.step(50))
```

The resumed model reaches step 100. To fork a saved state and change its threshold, use the [checkpoint tools](tools/experiment/checkpoint-guide.md).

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

## Crowd model with obstacles

`Crowd` represents pedestrians as circles that follow a sequence of waypoints. The model records the exit time when a pedestrian reaches the last waypoint. At initialization, it rejects routes that intersect obstacles in the rectangular walking area. During the simulation, it blocks moves that would overlap another pedestrian.

```python
import json
from pathlib import Path
import abmseed

scenario = json.loads(Path("tests/crowd.json").read_text())
crowd = abmseed.Crowd.from_data(scenario["config"], scenario["people"])
print(crowd.step(20))
print(crowd.snapshot())
```

In WebAssembly, create the same scenario with `new Crowd(configJson, peopleJson)`. Its `step` and `snapshot` methods return JSON strings. In Rust, pass a `CrowdConfig` and a `Vec<Pedestrian>` to `abmseed_models::Crowd::new`.

Supply the waypoints yourself. The model tests clearance around obstacles using expanded rectangles. Collision checks consider every pedestrian, and pedestrians may get stuck in congested areas. Using this model to predict evacuation times in real buildings requires further validation.

## Custom Rust models

The [standalone Cargo example](examples/external_model/Cargo.toml) shows how to define a model in a separate project. Run `cargo run --manifest-path examples/external_model/Cargo.toml` to advance its state and compare two conditions.

The external model example also shows how to bind a custom Rust model to Python and WebAssembly. Install maturin in a virtual environment, set up the WebAssembly toolchain, and run `./examples/external_model/verify-bindings.sh` to compare all balances after 100 steps across the three environments.

## Verification and project status

Install the Python wheel and run `./scripts/web.sh` first. Use the activated virtual environment and Node.js 22.

```sh
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-features --all-targets --locked -- -D warnings
cargo run --locked -q -p abmseed-models --example reference > target/reference.json
python tests/python_smoke.py
node tests/wasm_smoke.mjs
python -m unittest discover -s tests/experiment
```

The smoke tests compare both bindings with `target/reference.json`. The experiment tests exercise the Python tools in the checkout. See the [documentation index](docs/README.md) for measurement data and historical plans.

## License

Choose either the [MIT License](LICENSE-MIT) or the [Apache License, Version 2.0](LICENSE-APACHE).
