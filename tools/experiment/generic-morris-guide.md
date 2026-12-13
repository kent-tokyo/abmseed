# Morris screening for custom models

This repository experiment tool performs Morris elementary-effects screening for a Python simulator. It uses SALib 1.6 or later within the 1.x series for trajectory generation, NumPy for bootstrap sampling and SciPy for a normal quantile. It was tested with SALib 1.6.0. It is not included in the current published abmseed wheel.

```python
from tools.experiment import generic_morris as morris

spec = {'model':'example', 'revision':'v1', 'parameters':[
    {'name':'x', 'lower':-2, 'upper':2},
    {'name':'y', 'lower':1, 'upper':3}],
    'trajectories':32, 'levels':4, 'design_seed':17}

def model(parameters, seed):
    # Replace with a simulator that uses the supplied u64 seed.
    return {'result': 2*parameters['x'] + 3*parameters['y']}

design = morris.create_design(spec)
evaluation = morris.evaluate(design, model, seeds=[10, 11])
analysis = morris.analyze(evaluation, 'result', resamples=100, seed=9)
print(morris.mu_star(analysis, evaluation))
```

The 22 operations support design generation, validation, replay and CSV output; simulator evaluation, validation, replay and independent-seed reevaluation; analysis and validation; trajectory-level elementary effects; μ, μ*, σ and confidence intervals; ranking; sample and analysis exports; and a configuration summary. The function names are `create_design`, `inspect_design`, `replay_design`, `design_points`, `design_csv`, `evaluate`, `inspect_evaluation`, `replay_evaluation`, `reevaluate_independent`, `analyze`, `inspect_analysis`, `elementary_effects`, `mu`, `mu_star`, `sigma`, `confidence_intervals`, `rank_parameters`, `sample_rows`, `samples_csv`, `effects_csv`, `indices_csv` and `describe`.

Parameters are independent and uniformly ranged. Each generated trajectory changes every parameter exactly once, using the Morris grid step `levels / (2 * (levels - 1))` in normalized parameter space. Inspectors check grid positions and every trajectory step. The simulator receives the same explicit seeds at each design point and returns named, finite metrics. Results are averaged across those seeds before calculating effects. Therefore the estimand is the sensitivity of the finite-seed mean, not a separate decomposition of intrinsic simulation noise. Use `reevaluate_independent` with disjoint seeds to assess stability.

The tool computes signed elementary effects from output differences divided by the signed normalized grid step. Consequently an effect is expressed in output units per unit of normalized input, rather than per unit of the original parameter. μ is the mean signed effect, μ* is the mean absolute effect, and σ is the sample standard deviation of effects. A large σ may reflect nonlinear behavior or interactions; it does not identify a particular interacting pair. Bootstrap resampling of trajectory effects gives a normal-approximation confidence half-width for μ*. The reported interval is μ* ± that half-width, not a percentile interval, and may extend below zero. Results can be inaccurate with few trajectories.

Numerical calculations operate on the represented outputs directly and use centered, scaled standard deviations to reduce precision loss. They cannot recover distinctions already rounded away in model output. Constant outputs have zero elementary effects. The tool does not claim equivalence between an integer-rounded model parameter and its underlying continuous input; if a simulator rounds a parameter, the analysis describes that composed model.

Design, evaluation and analysis records use SHA-256 envelopes. The inspector verifies the design grid, trajectory steps, linked evaluation, individual effects and summary moments. Digests detect accidental changes, not intentional alteration or whether the simulator actually ran. Replay requires matching Python implementation and version, SALib, NumPy and SciPy versions. Model identity and revision are supplied by the caller. Preserve the model source, native engine version, observations and environment separately. Callbacks are trusted local code and exceptions stop the evaluation.

Inputs support 2–8 parameters, even grid levels from 4 to 20, 2–4,096 trajectories and at most 32,768 design rows. At most 32 distinct u64 simulation seeds, 16 metrics and 250,000 recorded metric values are supported. Bootstrap work is capped. These budgets do not enforce a wall-clock timeout on a simulator. CSV prefixes `parameter:` and `metric:` distinguish fields. Import seed columns as strings to preserve the full u64 range.

Run `python -m unittest discover -s tests/experiment -p test_generic_morris.py` with SALib installed. Tests compare a linear model to analytic effects and an interacting model to manually calculated effects, compare well-scaled results with SALib, check extreme scales and replay, and run a native Schelling model. Numerical tests skip without SALib; configuration validation still runs.
