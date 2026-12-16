# Approximate Bayesian computation with sequential Monte Carlo

This repository experiment tool calibrates a user-supplied stochastic model against observed summary statistics. It uses an ABC-SMC particle population with independent uniform priors, fixed nonincreasing tolerances, weighted ancestor selection and diagonal Gaussian perturbations. It is a Python reference implementation and is not included in the current published wheel. It uses the standard library and the existing experiment record envelope.

```python
from tools.experiment import abc_smc as abc

spec = {
    'parameters': [{'name': 'x', 'lower': -1, 'upper': 1}],
    'observed': {'outcome': {'target': 0.2, 'scale': 1}},
    'particles': 40,
    'tolerances': [0.8, 0.3],
    'seed': 17,
    'replicates': 2,
}

def model(parameters, seed):
    # Replace with a simulation that uses the supplied seed.
    return {'outcome': parameters['x']}

checkpoint = abc.initialize(spec)
checkpoint = abc.advance(checkpoint, model, max_proposals=5000)
if abc.progress(checkpoint)['complete']:
    print(abc.posterior_summary(checkpoint, 1, 'x'))
    prediction = abc.posterior_predictive(checkpoint, 1, model, draws=100, seed=81)
    print(abc.posterior_predictive_summary(prediction, checkpoint, 'outcome'))
```

A proposal is accepted when the Euclidean distance between averaged simulated summaries and observed targets is at most the current tolerance. Each summary difference is divided by its user-supplied positive scale first. Each model replicate receives a generated u64 seed, recorded for accepted particles. Later populations select previous particles by weight and perturb each parameter independently. Kernel standard deviations are the square roots of twice the weighted variances, floored at one millionth of each prior width. Out-of-prior proposals are rejected. Accepted particles are weighted by the inverse density of the previous weighted Gaussian mixture; the constant uniform prior density and common truncation normalization cancel when normalizing weights.

The 20 public operations cover:

| Operation | Purpose |
| --- | --- |
| `initialize` | Validate configuration and start a checkpoint |
| `inspect` | Validate and copy a checkpoint |
| `advance` | Run a bounded number of proposals, including partial populations |
| `progress` | Inspect completion, proposal counts and acceptance rates |
| `effective_sample_size` | Calculate weight-based ESS for one population |
| `posterior_quantile` | Calculate a weighted inverse-ECDF parameter quantile |
| `posterior_summary` | Calculate weighted mean, deviation and equal-tail interval |
| `particles_csv` | Export accepted particles and their simulation seeds |
| `posterior_resample` | Draw weighted particles with replacement |
| `posterior_predictive` | Simulate new seeded outcomes from weighted particles |
| `inspect_predictive` | Validate predictions against their source checkpoint |
| `population_diagnostics` | Report acceptance and weight concentration |
| `posterior_covariance` | Calculate the weighted parameter covariance matrix |
| `posterior_correlation` | Calculate correlations, returning null for zero variance |
| `posterior_histogram` | Generate a weighted histogram using fixed prior bounds |
| `posterior_kde` | Evaluate a weighted Gaussian kernel density estimate |
| `posterior_probability` | Calculate the mass in an inclusive parameter interval |
| `posterior_expectation` | Evaluate a trusted scalar function over weighted particles |
| `posterior_predictive_summary` | Summarize predictive draws and the observed target |
| `posterior_predictive_csv` | Export predictive seeds, parameters and summaries |

Checkpoints retain accepted particles, completed and partial populations, proposal and simulation counts, the RNG state including its Gaussian cache, the Python runtime, and configuration. They can be saved as JSON and resumed using `advance`. Resumption requires the same Python implementation and version. The caller must also preserve model code, its dependencies, any native engine version and input data. Those are not captured automatically. Model callbacks are trusted local code and exceptions stop the call. A failed call does not return a new checkpoint, though external side effects of a callback cannot be rolled back.

The SHA-256 envelope detects accidental changes but is not a signature. `inspect` verifies structure, distances, weights and RNG state; it cannot prove that simulations or rejected proposals were actually executed. Predictive records refer to their source digest and validate their selected parameters against that source, but do not independently verify the simulator's output. CSV seed fields are decimal text and should be imported as strings to preserve all 64 bits.

Bounds are independent uniform priors, not a general prior interface. Tolerances are user-selected rather than adaptive. The proposal is diagonal, so correlated parameters can mix slowly. With positive tolerance, the weighted particles approximate a tolerance-dependent posterior over the chosen summaries. The Gaussian KDE has no prior-boundary correction and can place density outside prior bounds. Credible intervals, ESS and predictive checks are conditional on the supplied model, priors, summaries and tolerance; they do not establish empirical model validity. Use held-out observations and independently chosen simulation seeds for assessment.

Limits are 2–200 particles, 1–8 continuous parameters, 1–16 summaries, 1–20 replicates, at most 50 tolerances, and 100,000 proposals per `advance` call. Proposals outside the prior count against that budget but do not invoke the simulator. A separate bound limits population-weight calculations. Neither proposal counts nor draw limits impose a wall-clock timeout on the user's simulator. Parameter bounds lie within ±1e6 and must be at least 1e-12 apart. Summary values lie within ±1e9 and scales within [1e-9, 1e9].

Run `python -m unittest discover -s tests/experiment -p test_abc_smc.py`. Tests include a deterministic model with an analytically uniform approximate posterior, an independent Gaussian-mixture weight calculation, interrupted JSON checkpoint replay, and a small native Schelling-model calibration.
