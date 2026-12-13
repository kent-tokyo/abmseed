# Fit metrics for observed and simulated data

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.fit_metrics` compares two explicitly aligned arrays of
observations and predictions. Callers must align records by time, location,
individual, or other appropriate key before calling it: the functions pair by
position and do not match keys or infer missing observations. Residuals are
prediction minus observation. Each function is callable independently from
Python and from the JSON CLI.

Available operations:

1. `residuals` — signed prediction errors.
2. `mean_error` — signed mean bias.
3. `median_error` — signed median bias.
4. `mean_absolute_error` — mean absolute error.
5. `median_absolute_error` — median absolute error.
6. `maximum_absolute_error` — maximum absolute error.
7. `mean_squared_error` — mean squared error.
8. `root_mean_squared_error` — root mean squared error.
9. `error_stddev` — sample standard deviation of signed errors.
10. `mean_absolute_percentage_error` — mean absolute relative error × 100.
11. `symmetric_absolute_percentage_error` — mean `2|p-o|/(|p|+|o|)` × 100.
12. `weighted_absolute_percentage_error` — `sum(|p-o|)/sum(|o|)` × 100.
13. `huber_loss` — mean Huber loss with positive `delta`.
14. `pinball_loss` — mean quantile loss for `0 < quantile < 1`.
15. `mean_squared_log_error` — mean squared difference of `log1p` values.
16. `root_mean_squared_log_error` — square root of that quantity.
17. `coefficient_of_determination` — `1 - SSE/SST` relative to the observed mean.
18. `explained_variance` — `1 - variance(errors)/variance(observations)`.
19. `pearson_correlation` — linear correlation.
20. `spearman_correlation` — correlation of average ranks, with ties.
21. `kendall_tau_b` — rank correlation corrected for ties.
22. `concordance_correlation` — Lin's concordance correlation coefficient.
23. `index_of_agreement` — Willmott's original index of agreement.
24. `relative_absolute_error` — sum absolute errors divided by observed absolute deviations from the mean.
25. `relative_squared_error` — SSE divided by observed SST.
26. `geometric_mean_absolute_error` — geometric mean of absolute errors.
27. `coverage` — complete-pair and missing counts for both arrays.

Pairs with either value `null` are excluded; other entries are validated even
if their partner is missing. Empty complete-pair sets yield `null` for scalar
metrics and an empty residual array. `coverage` reports exclusions so missing
values cannot silently disappear from an analysis. All numeric values must be
finite and within ±1e100; integers must be exactly representable as f64.
Inputs are capped at 100,000 entries. Kendall tau-b uses a quadratic algorithm
and is capped at 2,000 complete pairs.

Sample error standard deviation needs at least two pairs. Percentage error is
undefined if any complete observation is zero. Symmetric percentage error
assigns a zero contribution when both values are zero. Weighted absolute
percentage error is undefined when all observations are zero; it does not take
user-supplied weights. Log errors reject negative complete-pair values. Metrics
that divide by observation variance or deviation return `null` for a constant
observation series; correlations return `null` when their required variation
is absent. The index of agreement returns `null` for its zero denominator.
Unrepresentable ratios return `null`. The geometric mean is zero if any
absolute error is zero. These conventions should be considered before
comparing results with other packages.

```python
from tools.experiment import fit_metrics as fit
observed = [1.0, 2.0, None, 4.0]
predicted = [1.1, 1.9, 3.0, 4.2]
print(fit.coverage(observed, predicted))
print(fit.root_mean_squared_error(observed, predicted))
```

CLI operations use hyphens in place of underscores. For example,
`python -m tools.experiment.fit_metrics mean-absolute-error` reads
`{"observed":[1,2],"predicted":[1.1,1.9]}` from stdin. Huber and pinball
accept optional `delta` and `quantile` respectively. Output is JSON; undefined
values are `null`. Input parsing rejects duplicate JSON keys and non-finite
numbers.

These are descriptive fit measures. They do not establish independent sampling,
causality, goodness of calibration on unseen data, uncertainty, or real-world
validity. The functions run from the repository; they are not part of the
installed wheel API.
