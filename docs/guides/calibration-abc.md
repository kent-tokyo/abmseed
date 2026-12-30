# Calibrate an agent-based model with ABC-SMC in Python

Agent-based models usually have no likelihood you can write down. Approximate Bayesian computation (ABC) instead keeps the parameter values whose simulated summary statistics are close to the observed ones. `abmseed.calibration.abc_smc` does this in successive generations with a shrinking tolerance, and returns a posterior sample rather than a single best value.

```sh
python -m pip install abmseed
```

## Recover a known parameter

Before using real data, check that the method can recover a value you chose yourself. Here the "observed" share of similar neighbors comes from a Schelling model with threshold 40.

```python
import abmseed as ab
from abmseed import calibration

def share(threshold, seed):
    return ab.Schelling(32, 32, 80, threshold, seed).step(30)["same_neighbor_share"]

observed = [sum(share(40, seed) for seed in range(100, 120)) / 20]

def model(values, seed):
    return [share(round(values[0]), seed)]

result = calibration.abc_smc(model, {"threshold": (10, 70)}, observed,
                             scale=[0.02], particles=100, generations=4, seed=1)
print(result.mean()["threshold"])
print(result.quantile("threshold", 0.025), result.quantile("threshold", 0.975))
```

`model(values, seed)` must use the seed it is given: every proposal gets its own.

The threshold only changes behavior at certain fractions of eight neighbors, so several values give the same output. A wide posterior here is the correct answer: these data cannot tell those values apart.

## Practical advice

- Choose summary statistics that respond to the parameters. Run [Morris screening](sensitivity-analysis.md) first.
- Set `scale` to the typical noise of each statistic so that no statistic dominates the distance.
- `calibration.regression_adjust` corrects the final sample with a local linear regression.
- `calibration.calibrate` finds a single best point against target time series instead of a posterior.

See [calibration.md](../calibration.md) (Japanese) for the method details.
