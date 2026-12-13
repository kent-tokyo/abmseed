# Chronological validation of observed time series

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.rolling_validation` evaluates whether candidate selection based on earlier observations predicts later observations. It builds on [observed-calibration-guide.md](observed-calibration-guide.md) and requires an installed `abmseed` package. The complete observed dataset and predictions are embedded in the resulting record; avoid sharing data without authorization.

For each ordered, nonoverlapping validation window `[start, end)`, all observations with `tick < start` form the training set. Only those observations are used to rank candidates. The best training candidate is then evaluated on observations in the validation window using explicitly supplied simulation seeds disjoint from training seeds. Observations after the window are excluded from that fold. A previous validation window can become part of training for a later fold, as in expanding-window validation.

The workflow supports:

1. Preview chronological training, validation and excluded source indices.
2. Keep all measurements at the same tick on the same side of a split.
3. Use multiple ordered, nonoverlapping future windows.
4. Expand training data for later folds.
5. Preserve repeated observations and their individual weights.
6. Rank candidates using training observations only.
7. Preserve candidate order for tied training scores.
8. Select a candidate independently in each fold.
9. Evaluate each selected candidate on later observations.
10. Use simulation seeds distinct from the training seeds.
11. Retain each validation seed's prediction.
12. Record validation residuals and source observation indices.
13. Report weighted MAE, RMSE and bias for each fold.
14. Report pooled validation scores across folds.
15. Report validation scores by metric.
16. Preserve undefined predictions and report missing rows.
17. Inspect training rankings and selected-candidate training rows.
18. Select validation rows by tick or metric.
19. Rank defined residuals by absolute size.
20. Export validation residuals as CSV.
21. Export fold scores as CSV.
22. Export individual seed predictions as CSV.
23. Store digest-protected results and verify them by replay.

Example request:

```json
{
  "specification": {
    "width": 6,
    "height": 6,
    "seeds": [1, 2],
    "candidates": [
      {"id": 0, "density": 50, "threshold": 30},
      {"id": 1, "density": 80, "threshold": 40}
    ],
    "observations": [
      {"tick": 0, "metric": "population", "value": 18, "weight": 1},
      {"tick": 2, "metric": "population", "value": 28, "weight": 1},
      {"tick": 4, "metric": "population", "value": 28, "weight": 1}
    ]
  },
  "windows": [{"start": 1, "end": 3}, {"start": 3, "end": 5}],
  "validation_seeds": [3, 4]
}
```

```sh
python -m tools.experiment.rolling_validation plan < request.json
python -m tools.experiment.rolling_validation run < request.json > validation.json
python -m tools.experiment.rolling_validation check < validation.json > checked.json
python -m tools.experiment.rolling_validation selections < validation.json
python -m tools.experiment.rolling_validation overall < validation.json
python -m tools.experiment.rolling_validation residuals-csv < validation.json > residuals.csv
python -m tools.experiment.rolling_validation folds-csv < validation.json > folds.csv
python -m tools.experiment.rolling_validation predictions-csv < validation.json > predictions.csv
# {"record": <validation envelope>, "fold": 0}
python -m tools.experiment.rolling_validation training-ranking < fold-request.json
```

Other commands are `folds`, `fold`, `training-rows`, `validation-rows`, `fold-scores`, `metric-scores`, `missing`, `largest`, `at-tick`, `metric`, and `source`. See the CLI source for their input fields.

Every fold needs at least one earlier observation and one observation in its validation window. If every candidate has an undefined training score, the run fails. If any validation seed has an undefined prediction, the corresponding residual and any score containing it are null. The pooled score combines weighted validation rows, potentially selected by different candidates; metrics have different units, so weights must be chosen deliberately. Repeated observations are weighted separately and are not automatically independent.

Chronological separation prevents future observations in a fold from entering its candidate selection, but it does not prove that observations are independent, representative, or free from other leakage. Distinct simulation seeds address simulation randomness, not independence of measured data. Later folds may train on earlier validation observations. The first and last validation windows can cover only part of the dataset.

Each query replays all folds and simulations. Runtime increases with candidates, folds, seeds and observation ticks, and records retain all nested evaluation results. SHA-256 detects changes but is not a signature or proof of binary provenance. Use modest experiments and record the origin of observations separately.
