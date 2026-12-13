# Paired metric time series

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.paired_metric_series` compares caller-supplied time series from any model. It matches baseline and treatment replicas by seed, even when their input order differs, and analyzes each tick and metric separately. It requires no model-specific assumptions or extra packages.

The workflow provides:

1. Import multiple replicas for each condition.
2. Match replicas by distinct simulation seed.
3. Preserve baseline seed order.
4. Accept multiple ordered ticks per replica.
5. Preserve u64 seeds and ticks as decimal strings.
6. Accept multiple named metrics per sample.
7. Validate identical seed sets, ticks and metric names.
8. Preserve null metric values.
9. Reject unrepresentable integer-to-f64 conversions and paired differences.
10. Store a digest-protected paired artifact.
11. Inspect and validate the normalized artifact.
12. Inspect individual paired observations.
13. Follow one seed's metric series.
14. Count complete and missing pairs.
15. Report paired baseline and treatment means.
16. Report mean, median, minimum and maximum paired differences.
17. Report sample standard deviation and standard error.
18. Report paired standardized effect size and Pearson correlation.
19. Count positive, negative and zero differences.
20. Report statistics over all ticks for one metric.
21. Bootstrap a paired mean-difference interval at one tick and metric.
22. Export paired observations as CSV.
23. Export per-tick, per-metric summaries as CSV.

Example input:

```json
{
  "model": "exchange",
  "baseline_label": "base",
  "treatment_label": "policy",
  "baseline": [
    {"seed": "1", "samples": [{"tick": "0", "metrics": {"gini": 0.2}}, {"tick": "10", "metrics": {"gini": 0.3}}]},
    {"seed": "2", "samples": [{"tick": "0", "metrics": {"gini": 0.2}}, {"tick": "10", "metrics": {"gini": 0.4}}]}
  ],
  "treatment": [
    {"seed": "2", "samples": [{"tick": "0", "metrics": {"gini": 0.2}}, {"tick": "10", "metrics": {"gini": 0.35}}]},
    {"seed": "1", "samples": [{"tick": "0", "metrics": {"gini": 0.2}}, {"tick": "10", "metrics": {"gini": 0.25}}]}
  ]
}
```

Seeds and ticks must be canonical unsigned 64-bit decimal strings or integers; ticks must increase. Model, labels and metric names use 1–64 ASCII letters, digits, dots, underscores or hyphens, beginning with a letter or digit. Metric values must be finite numbers or null. Integers that cannot be represented exactly as binary64 are rejected to avoid silently changing them.

```sh
python -m tools.experiment.paired_metric_series create < input.json > paired.json
python -m tools.experiment.paired_metric_series inspect < paired.json > checked.json
python -m tools.experiment.paired_metric_series pairs-csv < paired.json > pairs.csv
python -m tools.experiment.paired_metric_series summaries-csv < paired.json > summaries.csv
# {"record": <paired envelope>, "tick": "10", "metric": "gini"}
python -m tools.experiment.paired_metric_series summary < summary-request.json
# {"record": <paired envelope>, "tick": "10", "metric": "gini", "seed": 7, "resamples": 1000, "confidence": 0.95}
python -m tools.experiment.paired_metric_series bootstrap < bootstrap-request.json
```

Other commands are `pairs`, `summary-series`, and `seed-series`; see the CLI source for input fields. Differences are treatment minus baseline. Means and correlation use complete pairs only. Sample standard deviation uses `n - 1`; standardized effect is mean difference divided by sample standard deviation. Undefined summaries are null. Missing counts overlap when both values are null.

Bootstrap resamples complete **paired differences**, not individual observations independently, and needs at least two complete pairs. It reports nearest-rank percentile bounds and the Python runtime and RNG seed. This preserves the pairing described in the [SciPy bootstrap documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html), but does not ensure that the seed-level pairs are independent or that the interval has exact coverage. Intervals are computed separately for each tick and metric; they are not simultaneous confidence bands and do not adjust for multiple comparisons.

Matching seed IDs does not establish that simulations share comparable initial conditions or random-number coupling. The tool validates the supplied data and its digest; it does not rerun the model, authenticate provenance, or validate results against observations. All replicas and summaries are held in memory, so use bounded datasets.

Bootstrap requests are limited to 100,000 resamples and 10,000,000 sampled values. Requests exceeding either limit fail before resampling; this bound does not eliminate the cost of validating or replaying the input record.

For extreme signed values, mean computation uses an exact-rational fallback if ordinary summation overflows, preserving small residuals after cancellation. The median handles subnormal midpoints without discarding representable values.
