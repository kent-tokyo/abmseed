# Sensitivity analysis of an agent-based model in Python (Morris and Sobol)

To find which parameters of a simulation matter, screen them first with the Morris method, which needs few runs, and then quantify the important ones with Sobol indices. `abmseed.calibration` has both. The model is any Python function that takes a list of parameter values and returns a number, so it does not have to be an abmseed model.

```sh
python -m pip install abmseed
```

## A model to analyze

Here the output is the final share of similar neighbors in a Schelling model. Occupancy and threshold are integers, so the values are rounded. Each call averages three seeds to reduce noise.

```python
import abmseed as ab
from abmseed import calibration

def segregation(values):
    density, threshold = (round(v) for v in values)
    runs = [ab.Schelling(32, 32, density, threshold, seed).step(30) for seed in (1, 2, 3)]
    return sum(r["same_neighbor_share"] for r in runs) / len(runs)

parameters = {"density": (60, 90), "threshold": (20, 60)}
```

## Screen with Morris

This takes `trajectories * (k + 1)` model runs for `k` parameters.

```python
for effect in calibration.morris(segregation, parameters, trajectories=10, seed=1):
    print(effect.parameter, round(effect.mu_star, 3), round(effect.sigma, 3))
```

A large `mu_star` means the parameter moves the output a lot. A large `sigma` compared with `mu_star` points to nonlinear effects or interactions.

## Quantify with Sobol indices

This takes `n * (k + 2)` model runs.

```python
for index in calibration.sobol(segregation, parameters, n=64, seed=1):
    print(index)
```

The first-order index is the share of output variance explained by one parameter alone; the total index adds its interactions. With a small `n` the estimates are rough, so increase `n` until they stop changing, or pass `resamples` to get 95% intervals. For smooth models, `sampling="sobol"` (with `n` a power of two) is much more accurate.

## Next

- [Calibrate parameters with ABC-SMC](calibration-abc.md)
- [Schelling model in Python](schelling-python.md)
