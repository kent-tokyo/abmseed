# Calibrate against observed time series

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.observed_calibration` evaluates Schelling candidates against explicitly supplied observations. It requires an installed `abmseed` package and is run from the repository root. The observations remain in the resulting artifact; do not use this workflow to publish data that you cannot share.

The workflow supports:

1. Import observations from CSV.
2. Validate tick, metric, value and weight.
3. Use `same_neighbor_share` observations.
4. Use `unhappy_count` observations.
5. Use `population` observations.
6. Use `moves` observations.
7. Assign an individual positive weight to each observation.
8. Include repeated measurements at the same tick and metric as separate observations.
9. Compare multiple density and threshold candidates.
10. Use explicit, distinct u64 simulation seeds shared by all candidates.
11. Measure initial state at tick zero.
12. Measure at irregularly spaced ticks.
13. Retain each seed's prediction.
14. Compute the ensemble mean for each observation.
15. Compute predicted-minus-observed residuals.
16. Compute weighted mean absolute error.
17. Compute weighted root mean square error.
18. Compute weighted bias.
19. Rank candidates by weighted mean absolute error, preserving input order for ties.
20. Reevaluate the same candidates and observations on disjoint simulation seeds.
21. Export residual and score tables as CSV.
22. Save digest-protected results and verify them by rerunning the engine.

The CSV columns must be exactly `tick,metric,value,weight`, in that order. Ticks are nonnegative u32 decimal integers. Values and weights are finite numbers; weights must be positive, shares must be in [0, 1], and count observations must be nonnegative. Count observations can be fractional when they represent measured averages. For example:

```csv
tick,metric,value,weight
0,population,80,1
10,same_neighbor_share,0.7,2
10,unhappy_count,12,0.1
```

A JSON specification embeds these rows and the candidates:

```json
{
  "width": 10,
  "height": 10,
  "seeds": [1, 2, 3],
  "candidates": [
    {"id": 0, "density": 80, "threshold": 30},
    {"id": 1, "density": 80, "threshold": 40}
  ],
  "observations": [
    {"tick": 0, "metric": "population", "value": 80, "weight": 1},
    {"tick": 10, "metric": "same_neighbor_share", "value": 0.7, "weight": 2}
  ]
}
```

```sh
python -m tools.experiment.observed_calibration import-csv < observations.csv > observations.json
python -m tools.experiment.observed_calibration evaluate < specification.json > calibration.json
python -m tools.experiment.observed_calibration rank < calibration.json > ranking.json
python -m tools.experiment.observed_calibration residuals-csv < calibration.json > residuals.csv
python -m tools.experiment.observed_calibration scores-csv < calibration.json > scores.csv
python -m tools.experiment.observed_calibration check < calibration.json > checked.json
# {"training": <calibration envelope>, "seeds": [4, 5, 6]}
python -m tools.experiment.observed_calibration holdout < holdout-request.json > holdout.json
python -m tools.experiment.observed_calibration check-holdout < holdout.json > checked-holdout.json
```

The prediction for an observation is the arithmetic mean over its seed-level predictions. If any seed has an undefined value, its mean and residual are null, the candidate score is null, and ranking excludes that candidate. `moves` is the number of successful moves in the last step at the observation tick; at tick zero it is zero. Weighted errors divide by the sum of all weights. Bias is prediction minus observation. Weights determine how metrics with different units contribute, so choose them deliberately.

Holdout reevaluation uses the same observations and candidates with new simulation seeds. It tests sensitivity to simulation randomness; it does **not** test generalization to independent observations. Repeated measurements are separate weighted terms, not automatically independent data. The user is responsible for the provenance and appropriate use of the supplied observations.

Every `check`, ranking, holdout, or CSV export reruns the relevant simulations. Records embed predictions, observations and the engine version; their SHA-256 digest detects modifications but does not authenticate the data or prove the binary's provenance. Runtime grows with the number of candidates, seeds and steps, and the complete output is held in memory.

For subnormal weighted contributions or severe signed cancellation, weighted error statistics use a higher-precision fallback. Previously saved records whose scores change under this correction must be regenerated before replay verification.
