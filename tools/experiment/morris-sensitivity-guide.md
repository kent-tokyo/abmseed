# Morris elementary-effects screening

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.morris_sensitivity` screens the effect of Schelling density and threshold using Morris trajectories. Each step changes one parameter, while the model output is averaged across the same explicit simulation seeds at every point. This complements the variance-based workflow in [sobol-sensitivity-guide.md](sobol-sensitivity-guide.md); Morris statistics are not Sobol variance fractions.

The workflow supports:

1. Configurable density bounds.
2. Configurable threshold bounds.
3. An even-level integer grid.
4. Explicit, reproducible trajectory-generation seeds.
5. Randomized parameter order in each trajectory.
6. Randomized increase or decrease for each parameter.
7. One parameter change per trajectory step.
8. Digest-protected designs.
9. Design replay with recorded Python runtime information.
10. Configurable lattice dimensions and model steps.
11. Same-neighbor share as the response.
12. Unhappy count as the response.
13. Population as the response.
14. Final-step moves as the response.
15. Distinct simulation seeds shared across design points.
16. Individual seed predictions and ensemble means.
17. Reuse of repeated parameter-pair simulations.
18. Signed elementary effects for each parameter and trajectory.
19. Mean signed effect (`mu`).
20. Mean absolute effect (`mu_star`).
21. Sample standard deviation of effects (`sigma`).
22. Paired-trajectory bootstrap intervals for `mu_star`.
23. Reevaluation with disjoint simulation seeds.
24. CSV exports for designs, seed predictions, effects and summaries.
25. Digest-protected runs and engine replay verification.

Design input:

```json
{"trajectories": 20, "levels": 4, "seed": 17,
 "bounds": {"density": [60, 90], "threshold": [0, 99]}}
```

Bounds are inclusive integer percentages. Levels must be even and at least four; each bound span must be divisible by `levels - 1`, so every grid point is an integer. Sampling is restricted to this grid, not the complete integer range. Each trajectory has three points and two changes. The normalized step magnitude is `levels / (2 * (levels - 1))`.

Model configuration:

```json
{"width": 32, "height": 32, "steps": 30, "metric": "same_neighbor_share", "seeds": [1, 2, 3]}
```

```sh
python -m tools.experiment.morris_sensitivity design < design-spec.json > design.json
python -m tools.experiment.morris_sensitivity check-design < design.json > checked-design.json
# {"design": <design envelope>, "config": <model configuration>}
python -m tools.experiment.morris_sensitivity run < run-request.json > run.json
python -m tools.experiment.morris_sensitivity check < run.json > checked-run.json
python -m tools.experiment.morris_sensitivity design-csv < design.json > design.csv
python -m tools.experiment.morris_sensitivity samples-csv < run.json > samples.csv
python -m tools.experiment.morris_sensitivity effects-csv < run.json > effects.csv
python -m tools.experiment.morris_sensitivity summary-csv < run.json > summary.csv
# {"run": <run envelope>, "seed": 19, "resamples": 1000, "confidence": 0.95}
python -m tools.experiment.morris_sensitivity bootstrap < bootstrap-request.json > intervals.json
# {"run": <run envelope>, "seeds": [4, 5, 6]}
python -m tools.experiment.morris_sensitivity reevaluate < reevaluation-request.json > reevaluation.json
python -m tools.experiment.morris_sensitivity check-reevaluation < reevaluation.json > checked-reevaluation.json
```

An elementary effect is the change in the ensemble mean divided by the signed change in the parameter normalized to its bounds. `mu_star` is the mean absolute effect; `sigma` is the sample standard deviation. See the [SALib Morris API](https://salib.readthedocs.io/en/stable/api.html) for the standard interpretation of these summaries. A large `sigma` can reflect nonlinearities, interactions, or both; it does not identify a specific interaction partner. Signed effects can cancel in `mu`.

If the selected metric is undefined for any point and seed, the run fails instead of silently discarding a trajectory. Bootstrap resamples complete trajectories, retaining parameter pairing, and reports percentile intervals conditional on the selected simulation seeds. Disjoint-seed reevaluation helps assess simulation randomness; it does not establish empirical validity. Results depend on the chosen bounds, grid and trajectory count.

Before duplicate parameter pairs are cached, the run requires `3 * trajectories * number_of_seeds` simulations. Every check, export, bootstrap or reevaluation replays the relevant model runs, and full results are held in memory. Digests detect accidental changes but do not authenticate the source or binary.

Bootstrap requests are limited to 100,000 resamples and 10,000,000 sampled values. Requests exceeding either limit fail before resampling; this bound does not eliminate the cost of validating or replaying the input record.
