# Sobol sensitivity for custom models

This repository experiment tool uses SALib to estimate first-order, total-order and optional pairwise second-order Sobol indices for any Python simulator. Install SALib, NumPy and SciPy separately. This adapter was tested with SALib 1.6.0; it is not part of the current published abmseed wheel.

```python
from tools.experiment import generic_sobol as sobol

spec = {'model':'product', 'revision':'v1', 'parameters':[
    {'name':'x', 'lower':0, 'upper':1},
    {'name':'y', 'lower':0, 'upper':1},
    {'name':'z', 'lower':0, 'upper':1}],
    'base_samples':256, 'second_order':True, 'design_seed':17}

def model(parameters, seed):
    # Replace with a simulator that uses the supplied u64 seed.
    return {'result': parameters['x'] * parameters['y']}

design = sobol.create_design(spec)
evaluation = sobol.evaluate(design, model, seeds=[10, 11])
analysis = sobol.analyze(evaluation, 'result', resamples=100, seed=9)
print(sobol.first_order(analysis, evaluation))
print(sobol.second_order(analysis, evaluation))
```

The 21 operations cover design creation, verification, replay and CSV export; model evaluation, verification, replay and independent-seed reevaluation; index calculation and validation; first-, total- and second-order results; parameter and interaction ranking; confidence intervals; sample and index CSV export; and a configuration summary. The exact function names are `create_design`, `inspect_design`, `replay_design`, `design_points`, `design_csv`, `evaluate`, `inspect_evaluation`, `replay_evaluation`, `reevaluate_independent`, `analyze`, `inspect_analysis`, `first_order`, `total_order`, `second_order`, `rank_parameters`, `rank_interactions`, `confidence_intervals`, `sample_rows`, `samples_csv`, `indices_csv` and `describe`.

Designs use scrambled Sobol sequences with independent uniform parameter ranges, a power-of-two base sample size and explicit design seed. SALib's pick-freeze design supplies A, B and hybrid rows. Every design row is evaluated with the same explicit simulation seeds. Multiple returned metrics are allowed, and each metric is averaged across those seeds before analysis. The resulting indices describe variance of that finite-seed mean, conditional on the supplied uniform priors; they do not separately apportion intrinsic stochastic simulation variance. Use independent simulation seeds through `reevaluate_independent` to assess the stability of findings.

SALib calculates the sensitivity estimators and bootstrap-based normal-approximation confidence half-widths. These are not percentile-bootstrap intervals. Sampling variability can yield estimates below zero or above one, and results are not clipped. Constant responses or base A/B variance too small for SALib's estimator are rejected instead of being reported as zero sensitivity. Responses are centered and scaled before analysis to reduce overflow, underflow and large-offset precision loss. A finite design and confidence interval do not guarantee that all interactions have been discovered.

All design, evaluation and analysis records use SHA-256 envelopes. Inspectors validate shape, bounds, hybrid rows, metrics and provenance links. Digests detect accidental changes but are not signatures; they do not prove that a simulator ran. `replay_design` and `replay_evaluation` require the same Python implementation and version, NumPy, SciPy and SALib versions. The model name and revision are supplied by the caller. Preserve the model source, native engine version, observation data and environment separately. Callbacks are trusted local code and exceptions stop evaluation.

Two to eight parameters are supported. Base sample counts must be powers of two from 4 to 4,096, subject to a 32,768 design-row limit. At most 32 distinct u64 simulation seeds and 16 metrics may be used, with a combined 250,000 metric-value limit. Bootstrap work is also bounded. These limits do not impose a wall-clock timeout on a simulation. CSV prefixes `parameter:` and `metric:` distinguish fields, and simulation seeds remain decimal text; import them as strings to preserve u64 values.

Run `python -m unittest discover -s tests/experiment -p test_generic_sobol.py` with SALib installed. Tests cover analytical indices for product and Ishigami models, interactions, tiny and large-offset responses, deterministic design and model replay, independent seeds, malformed records, and the native Schelling model. Without SALib, configuration validation still runs and numerical tests skip.
