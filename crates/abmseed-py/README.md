# abmseed

abmseed is an agent-based modeling (ABM) and simulation library written in Rust, with Python bindings. Use it to run models of social and economic systems, compare conditions on matching random seeds, and calibrate parameters. The API is still evolving.

- Built-in models: Schelling segregation, Boids, SIR epidemic, Sugarscape, traffic, voter, Ising, Minority Game, double auction and [more](https://kent-tokyo.github.io/abmseed/docs/models/)
- Your own models in Python: experiments, parameter sweeps and pandas or Polars output
- Analysis: paired bootstrap intervals, Morris and Sobol sensitivity analysis, ABC-SMC and calibration, linear and logistic regression with fixed effects and cluster-robust errors
- The simulation engine is pure Rust, with no C, C++ or Fortran libraries; PyO3 connects it to Python
- The same Rust code also runs natively and in [WebAssembly](https://www.npmjs.com/package/abmseed-wasm)

## Install

```sh
python -m pip install abmseed         # Python 3.10 or later
python -m pip install 'abmseed[plot]' # adds matplotlib plotting
```

Wheels are available for macOS arm64, Linux x86_64 and Windows x64.

## Quick start

```python
import abmseed as ab

# 256x256 grid, 80% occupied, residents want 30% similar neighbors, seed 17
town = ab.Schelling(256, 256, 80, 30, 17)
print(town.step(100))

# Compare thresholds of 30% and 40% on the same 20 initial grids
print(ab.compare(64, 64, 80, [30, 40], list(range(20)), 50)["mean_and_ci95"])
```

## Documentation

- [Built-in models](https://kent-tokyo.github.io/abmseed/docs/models/)
- [abmseed compared with Mesa and krABMaga](https://kent-tokyo.github.io/abmseed/docs/comparison/)
- [Migrating from Mesa](https://kent-tokyo.github.io/abmseed/docs/mesa-migration/)
- [Jupyter tutorials](https://github.com/kent-tokyo/abmseed/tree/main/examples/tutorials)
- [Model Gallery in the browser](https://kent-tokyo.github.io/abmseed/gallery/)
- [Source and issues](https://github.com/kent-tokyo/abmseed)

License: MIT or Apache-2.0.
