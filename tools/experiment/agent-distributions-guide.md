# Seeded agent attribute distributions

Use `sample(name, count, seed, **parameters)` to generate initial agent attributes or inputs to a Python-defined simulation. The tool is in the repository's experiment directory. It is not included in the current published wheel and does not provide the Rust engine's counter-based parallel RNG.

```python
from tools.experiment.agent_distributions import sample

wealth = sample('lognormal', 1000, 73, mean=1.0, stddev=0.5)
activity = sample('bernoulli', 1000, 74, p=0.3)
```

The seed creates a fresh Python `random.Random` instance for each call. Record the seed, parameters, Python implementation and Python version along with the output. Results are reproducible for the same implementation and version. Equal seeds intentionally produce correlated streams; use distinct recorded seeds when that is not desired.

| Distribution | Parameters | Convention |
| --- | --- | --- |
| `uniform` | `low`, `high` | Continuous endpoints; floating-point rounding can include `high` |
| `discrete_uniform` | `low`, `high` | Inclusive integer endpoints |
| `bernoulli` | `p` | Integer 0 or 1 |
| `binomial` | `trials`, `p` | Number of successes |
| `geometric` | `p` | Trials up to and including first success |
| `poisson` | `rate` | Nonnegative rate, at most 100 |
| `exponential` | `rate` | Positive rate |
| `gamma` | `shape`, `scale` | Positive shape and scale |
| `beta` | `alpha`, `beta` | Positive shapes |
| `normal` | `mean`, `stddev` | Standard deviation may be zero |
| `lognormal` | `mean`, `stddev` | Parameters of the underlying normal distribution |
| `triangular` | `low`, `mode`, `high` | Mode within inclusive bounds |
| `weibull` | `shape`, `scale` | Positive shape and scale |
| `pareto` | `shape`, `scale` | Type I, with minimum `scale` |
| `von_mises` | `mu`, `kappa` | Angles in radians, output in [0, 2π] |
| `logistic` | `location`, `scale` | Positive scale |
| `laplace` | `location`, `scale` | Positive scale |
| `cauchy` | `location`, `scale` | No finite mean or variance |
| `gumbel` | `location`, `scale` | Right-skewed Gumbel distribution |
| `rayleigh` | `scale` | Positive scale |

Up to 100,000 samples are allowed. Binomial and Poisson work is additionally bounded to five million expected elementary operations; the actual Poisson loop is random. Input parameters must be finite and within ±1e100, and the seed must fit in an unsigned 64-bit integer. Discrete uniform endpoints must be integers within ±2^53. Numeric overflow raises `ValueError` rather than returning non-finite values. Floating-point rounding and the finite resolution of Python's random generator limit tail accuracy. Distribution tests and SciPy comparisons cover ordinary parameters, not all extreme parameter combinations.

Run `python -m unittest discover -s tests/experiment -p test_agent_distributions.py` from the repository root.
