# abmseed

[![codecov](https://codecov.io/gh/kent-tokyo/abmseed/graph/badge.svg)](https://codecov.io/gh/kent-tokyo/abmseed)
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-blue.svg)](https://deepwiki.com/kent-tokyo/abmseed)

English · [日本語](README_ja.md)

abmseed is an agent-based modeling (ABM) and simulation library for economic and social systems, written in Rust and usable from Rust, Python and WebAssembly. It is for researchers, students and developers who want fast, reproducible experiments: the same seed gives the same result in all three environments. It includes [built-in models](docs/models.md) such as Schelling segregation, Boids, SIR epidemics, Sugarscape and a double auction, plus paired comparisons, sensitivity analysis and calibration. The API is still evolving.

[Built-in models](docs/models.md) · [Compared with Mesa, Agents.jl, NetLogo and krABMaga](docs/comparison.md) · [Benchmarks](docs/benchmarks.md) · [Mesa migration guide](docs/mesa-migration.md) · Guides: [Schelling in Python](docs/guides/schelling-python.md), [sensitivity analysis](docs/guides/sensitivity-analysis.md), [ABC calibration](docs/guides/calibration-abc.md) · [Model Gallery](https://kent-tokyo.github.io/abmseed/gallery/) · [abmseed.io](https://abmseed.io)

On a 4 vCPU Linux cloud container, abmseed ran a 256×256 Schelling segregation model for 100 steps in 31.3 ms, compared with 487 ms for krABMaga 0.6.2 on its own grid. Both timings are medians of 10 serial runs. The two implementations used the same synchronous update rules, and the grid and each agent's position matched at every step. [Benchmark setup and raw data](docs/measurements.md)

## Pure Rust

The Rust library is pure Rust. `abmseed` and the crates it re-exports compile and link no C, C++ or Fortran code, directly or through a dependency, with any feature on any platform. Their own code contains no `unsafe` blocks (`#![forbid(unsafe_code)]`). CI checks the dependencies on every pull request with [`scripts/check-pure-rust.py`](scripts/check-pure-rust.py).

The Python and WebAssembly packages wrap the same Rust code. They have to call their host's interface, so the Python extension links to Python through PyO3. The Python package also contains some Python code: conversion, tables, plotting, and a few analysis modules (`timeseries`, `geometry2d`, `mixing`, `binary_bayes`, `weighted_sample`, `design`) that are being moved to Rust.

## Run an experiment

Use a stable Rust toolchain that supports Edition 2024. The Rust core and models can run on their own.

```sh
cargo test --locked
cargo run --release --locked -p abmseed-models --features parallel --example paired > paired.json
```

The paired experiment runs the Schelling model for 100 steps at satisfaction thresholds of 30% and 40%, using the same 100 initial grids in both conditions. The output includes the difference for each pair, the mean difference, a 95% interval based on 1,000 bootstrap resamples of whole pairs, and the first agent whose decision diverged in the pair with the largest absolute difference. Seeds are stored as decimal strings to preserve precision in JSON.

```rust
use abmseed::{Model, models::Schelling};

fn main() -> Result<(), &'static str> {
    let mut town = Schelling::new(256, 256, 80, 30, 17)?;
    let first = town.first_divergence(40, 100)?;
    println!("{first:?}");
    println!("{:?}", town.run(100));
    Ok(())
}
```

The grid wraps in both directions. Each resident looks at the occupied cells among its eight neighbors. If the share of neighbors in the same group falls below the threshold, the resident picks a cell that was vacant at the start of the step. When several residents pick the same cell, a random draw selects one to move. Residents without neighbors stay put and are excluded from the average share. Occupancy is an integer percentage, and the resident count is rounded down. The grid is a row-major byte array with `0` for vacant cells and `1` and `2` for the two groups.

## Install

```sh
cargo add abmseed --features models   # Rust
python -m pip install abmseed         # Python 3.10 or later
npm install abmseed-wasm              # WebAssembly ES module
```

The Rust features need abmseed 0.7.0 or later. With 0.6.1 or earlier, add `abmseed-models` and the other crates directly.

Wheels are available for macOS arm64, Linux x86_64, and Windows x64. Each release on GitHub also includes the standalone demo and `SHA256SUMS`. See [Releasing abmseed](docs/releasing.md) for how packages are built and checked.

## Rust API

`abmseed` is an umbrella crate, so one dependency covers the whole library. Its root has `Model` for custom models, order-preserving `sweep`, `paired_interval`, grids, random sampling, and event scheduling. The rest is behind Cargo features, all off by default:

| Feature | Module | Contents |
| --- | --- | --- |
| `models` | `abmseed::models` | Built-in models (`Schelling`, `Exchange`, `Market`, `Voter`, `Ising`, `Flock`, `Crowd` and others) and `compare` |
| `market` | `abmseed::market` | General market engine |
| `calibration` | `abmseed::calibration` | Sensitivity analysis, ABC-SMC and calibration |
| `housing` | `abmseed::housing` | Housing-market model; also enables `market` and `calibration` |
| `full` | all of the above | |
| `parallel` | | Multi-threaded execution in every enabled module |

The modules are separate crates that you can also depend on directly:

| Package | Main features |
| --- | --- |
| abmseed | Umbrella crate: re-exports the five crates listed next |
| abmseed-core | `Model`, random draws, grids, graphs, scheduling, sweeps, and statistics |
| abmseed-models | Built-in models |
| abmseed-market | General market engine |
| abmseed-calibration | Sensitivity analysis, ABC-SMC and calibration |
| abmseed-housing | Housing-market model |
| abmseed-py | Python extension built with PyO3 |
| abmseed-wasm | ES module, type declarations, and an optional browser demo |

In a synchronous model, implement `Model::step` to advance the state and `observe` to return statistics. Use `Schedule<T>` for discrete events. The queue orders events by ascending time, ascending numeric priority, and insertion order. Use each `Ticket` with the queue that issued it.

With the `parallel` feature enabled, `sweep` runs independent trials concurrently. In the Schelling model, `set_parallel(true)` parallelizes the computation of individual agents' proposed moves on grids of at least 2^19 cells; smaller grids run faster on one thread and stay serial. Set the thread count with `RAYON_NUM_THREADS`. Random draws are keyed by purpose and agent ID, so changing the order of execution leaves those draws unchanged.

Run the synchronous network model with `cargo run -p abmseed --example network_diffusion`. It uses `Graph` neighbors and agent IDs to report the spread of information at each step as CSV.

## Python

Coming from Mesa? The [Mesa migration guide](docs/mesa-migration.md) maps Mesa's API to abmseed and ports a model step by step. The [Jupyter tutorials](examples/tutorials/README.md) cover a first experiment, custom agents with pandas and Polars, and a checked Mesa port. See [research examples](examples/research/README.md) for repeated games and a paired experiment notebook.

To draw grids, agents, time series and animations with matplotlib, install `abmseed[plot]` and see [Plotting abmseed models](docs/visualization.md).

Sensitivity analysis, calibration and the housing-market model are available from Python too:

```python
from abmseed import calibration, housing

shock = housing.scenario(annual_rate_bps=housing.path(150, (24, 250)))

def centre_price(values):
    config = housing.configure({"demand_scale": values[0], "buyer_power_bps": values[1]})
    series = housing.simulate(config, shock, seeds=[1, 2], periods=8)
    return series["center.price_index"][7]

for effect in calibration.morris(centre_price, {"demand_scale": (0.8, 1.2),
                                                "buyer_power_bps": (1000, 6000)},
                                 trajectories=4):
    print(effect.parameter, round(effect.mu_star))
```

`abmseed.calibration` also has `sobol`, `abc_smc` and `calibrate`. `abmseed.regression` summarizes results with linear and logistic regression and partial (rank) correlation ([guide](docs/regression.md), Japanese). See [calibration](docs/calibration.md), [the housing model](docs/housing-model.md), and [which features are available from Rust, Python and Wasm](docs/feature-matrix.md).

Use Python 3.10 or later. Install abmseed from PyPI in a virtual environment.

```sh
python -m pip install abmseed
python -c "import abmseed; abmseed.self_check()"
```

To build the wheel from source, install maturin and run the following commands.

```sh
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
grid_array = town.snapshot_numpy()  # Read-only NumPy array shaped (height, width)
positions = town.agent_positions()  # Row-major cell positions indexed by agent ID
print(ab.compare(256, 256, 80, [30, 40], list(range(100)), 100)["mean_and_ci95"])
print(ab.schelling_sweep(100, 100, 80, [20, 40, 60], [17, 18], 100))
print(ab.bootstrap_mean([0.3, 0.4, 0.5], seed=17, confidence=0.95, resamples=1000))
print(ab.exchange(1000, 1, 17, 100))
print(ab.exchange_batch(1000, 1, [17, 18, 19], 100))
print(ab.market(100, 500, 17, 1000))
```

`schelling_sweep` runs every threshold and seed combination. For each threshold, it returns `[threshold, [[seed_string, result], ...]]` in input order.

`exchange_batch` runs independent trials in parallel and returns `[seed_string, result]` pairs in seed input order. See the [event-driven market example](examples/python/event_market.py) for building events in Python and the [Python majority-grid example](examples/python/majority_grid.py) for a custom model on a periodic grid.

## Browser and WebAssembly

```sh
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.125 --locked
./scripts/web.sh
npm pack ./target/web --pack-destination target
```

`target/abmseed-demo.html` is a standalone demo with embedded WebAssembly, and `target/abmseed-housing-demo.html` is an interactive housing-market simulator ([docs](docs/housing-model.md)). To serve the split demo over HTTP, use the entire `target/demo/` directory. For library use, import the ES module in `target/web/`.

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

`target/demo/gallery/` is the Model Gallery: Langton's ant, Boids, Schelling, ant foraging, traffic jams, the Game of Life, Sugarscape, the Minority Game, an evolutionary game, a sandpile, an epidemic, a growing network, the spread of culture, opinion formation, a threshold cascade, a double auction, investor herding and a spatial prisoner's dilemma with adjustable parameters. It is published at <https://kent-tokyo.github.io/abmseed/gallery/>.

## MCP server

[`mcp/`](mcp/README.md) lets an AI assistant run the built-in models through the Model Context Protocol.

## FAQ

**Is abmseed a replacement for Mesa?** For some uses. It suits paired experiments, reproducibility and speed with built-in models. Mesa has a larger ecosystem and interactive visualization. See the [comparison](docs/comparison.md).

**Can I write my own model in Python?** Yes. Give `abmseed.experiment` a Python class with `step` and `metrics`. Python code runs at Python speed unless it uses [`abmseed.bulk`](docs/python-bulk.md).

**Are the models validated against real data?** No. They are for study and experiments. The [verification catalog](docs/verification-catalog.md) lists what has and has not been checked for each model.

## Citing and compatibility

Cite abmseed with [CITATION.cff](CITATION.cff) and name the version you ran. [Compatibility and versioning](docs/stability.md) says what stays stable between releases.

## Verification and project status

```sh
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-features --all-targets --locked -- -D warnings
cargo run --locked -q -p abmseed-models --example reference > target/reference.json
python tests/python_smoke.py
node tests/wasm_smoke.mjs
```

The last two commands check the built wheel and WebAssembly module against the Rust reference output. Rust implements the models, experiments, and browser grid rendering. Python and JavaScript are used in the bindings, examples, tests, research tools and [the Python parts listed above](#pure-rust).

- [Documentation index](docs/README.md): every guide, model specification and analysis module. These files describe the main branch; [the web pages](https://kent-tokyo.github.io/abmseed/docs/overview/) describe the latest release
- [Benchmarks and comparisons (Japanese)](docs/measurements.md)
- [Lean 4 proofs and TLA+ specifications](formal/README.md): 65 theorems without `sorry`, using core Lean only, on conservation laws, pricing rules, loan repayment, traffic, lattice geometry, the sandpile, threshold cascades and auctions. They prove properties of the specifications; the Rust code is checked against test vectors generated from the same Lean definitions
- [Verification catalog (Japanese)](docs/verification-catalog.md): for each built-in model, the specification, reference-implementation checks, exhaustive checks, [Lean proofs](formal/README.md), Rust/Python/Wasm agreement, and comparisons with theory, with experiment records and what is not verified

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
print(result["first_decision"], result["first_movement"])
```

An experiment record stores the format and engine versions, random number scheme, update method, and FNV-1a fingerprint of the initial grid. The fingerprint provides a non-cryptographic reproducibility check. The decision and movement traces locate the first observed differences.

The [standalone Cargo example](examples/external_model/Cargo.toml) shows how to define a model in a separate project. Run `cargo run --manifest-path examples/external_model/Cargo.toml` to advance its state and compare two conditions.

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

The Rust Schelling example can save an experiment record to a file and replay it.

```sh
cargo run --release --locked -q -p abmseed-models --example replay -- create 75 > experiment.json
cargo run --release --locked -q -p abmseed-models --example replay -- run < experiment.json
```

The external model example also shows how to bind a custom Rust model to Python and WebAssembly. Install maturin in a virtual environment, set up the WebAssembly toolchain, and run `./examples/external_model/verify-bindings.sh` to compare all balances after 100 steps across the three environments.
