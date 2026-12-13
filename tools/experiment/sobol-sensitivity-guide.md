# Variance-based sensitivity for Schelling experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.sobol_sensitivity` estimates first-order and total-order Sobol indices for density and threshold, including their interactions. It requires the installed `abmseed` engine. It draws independent, uniformly distributed **integer** parameter values within inclusive bounds using Python's seeded `random.Random`; this is IID Monte Carlo, not a Sobol low-discrepancy sequence.

The workflow supports:

1. Configurable density bounds.
2. Configurable threshold bounds.
3. Fixed parameter bounds when needed.
4. Reproducible IID sample generation with an explicit design seed.
5. Paired A and B sample matrices.
6. Density pick-freeze hybrids.
7. Threshold pick-freeze hybrids.
8. Digest-protected design records.
9. Design replay with recorded Python runtime information.
10. Configurable lattice dimensions and step count, including tick zero.
11. Same-neighbor share as the response.
12. Unhappy count as the response.
13. Population as the response.
14. Moves in the final step as the response.
15. Explicit, distinct simulation seeds shared across all parameter points.
16. Per-seed predictions and ensemble means.
17. Reuse of simulations at identical parameter pairs.
18. Estimated output variance.
19. First-order indices for both parameters.
20. Total-order indices for both parameters.
21. Paired-bootstrap percentile intervals.
22. Reevaluation on disjoint simulation seeds.
23. Sample and index CSV exports.
24. Digest-protected runs and engine replay verification.

Design input:

```json
{"samples": 1000, "seed": 17, "bounds": {"density": [40, 90], "threshold": [10, 80]}}
```

Model configuration:

```json
{"width": 32, "height": 32, "steps": 30, "metric": "same_neighbor_share", "seeds": [1, 2, 3]}
```

CLI examples:

```sh
python -m tools.experiment.sobol_sensitivity design < design-spec.json > design.json
python -m tools.experiment.sobol_sensitivity check-design < design.json > checked-design.json
# {"design": <design envelope>, "config": <model configuration>}
python -m tools.experiment.sobol_sensitivity run < run-request.json > run.json
python -m tools.experiment.sobol_sensitivity check < run.json > checked-run.json
python -m tools.experiment.sobol_sensitivity indices-csv < run.json > indices.csv
python -m tools.experiment.sobol_sensitivity samples-csv < run.json > samples.csv
# {"run": <run envelope>, "seed": 19, "resamples": 1000, "confidence": 0.95}
python -m tools.experiment.sobol_sensitivity bootstrap < bootstrap-request.json > intervals.json
# {"run": <run envelope>, "seeds": [4, 5, 6]}
python -m tools.experiment.sobol_sensitivity reevaluate < reevaluation-request.json > reevaluation.json
python -m tools.experiment.sobol_sensitivity check-reevaluation < reevaluation.json > checked-reevaluation.json
```

For each pair A and B, the hybrid ABᵢ takes coordinate i from B and the other coordinate from A. The response at each point is the arithmetic mean over the specified simulation seeds. With `m` the mean and `V` the population variance of the pooled A and B outputs, the estimators are `mean((B-m) * (ABᵢ-A)) / V` for first order and `mean((A-ABᵢ)^2) / (2*V)` for total order. The first-order formula is centered to improve numerical stability. The estimator family follows [SALib's documented Sobol analysis](https://salib.readthedocs.io/en/latest/_modules/SALib/analyze/sobol.html). The reported indices are not clipped; finite Monte Carlo estimates can be negative or exceed one.

If output variance is zero, indices are null. An undefined response for any point or seed causes the run to fail rather than silently altering paired samples. Bootstrap resamples whole A/B/hybrid rows, preserving pairing. It reports how many resamples had nonzero variance and returns null bounds if none did. These intervals describe uncertainty from this IID parameter sample conditional on the selected simulation seeds; they do not quantify intrinsic simulation noise, observational uncertainty or model validity. Disjoint-seed reevaluation helps assess sensitivity to simulation randomness but is not independent empirical validation.

Indices depend on the chosen input distributions and bounds. The tool assumes density and threshold are independent uniform integers. Small sample sizes can be highly inaccurate; inspect convergence across larger sample sizes and independent design seeds. The model requires up to `4 * samples * number_of_seeds` simulations before duplicate parameter pairs are cached. Every check, export, bootstrap or reevaluation replays the run, and records hold all sample results in memory. Digests detect accidental changes but do not authenticate the source or binary.

Bootstrap requests are limited to 100,000 resamples and 10,000,000 sampled values. Requests exceeding either limit fail before resampling; this bound does not eliminate the cost of validating or replaying the input record.

When floating-point scaling would erase a nonzero variance or sensitivity product, the estimator uses an exact-rational fallback for at most 10,000 sample pairs. It rejects results that cannot be represented as finite f64 values rather than reporting a false zero.
