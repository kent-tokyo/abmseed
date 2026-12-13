# Uncertainty analysis

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.uncertainty_analysis` provides bounded, model-independent
inference on arrays supplied by the caller. It does not run simulations or
match trials by seed. Before calling a paired operation, align the arrays so
that position `i` represents the same experimental unit in both conditions.
For example, the paired-metric-series workflow can provide matching seed rows.

The module offers these independently callable operations:

1. `mean_interval` — bootstrap mean.
2. `median_interval` — bootstrap median.
3. `quantile_interval` — bootstrap linearly interpolated sample quantile.
4. `trimmed_mean_interval` — bootstrap symmetrically trimmed mean.
5. `variance_interval` — bootstrap sample variance.
6. `stddev_interval` — bootstrap sample standard deviation.
7. `mad_interval` — bootstrap median absolute deviation from the median.
8. `gini_interval` — bootstrap Gini coefficient for nonnegative values.
9. `paired_mean_interval` — paired mean difference.
10. `paired_median_interval` — paired median difference.
11. `paired_effect_interval` — paired mean difference divided by its sample standard deviation (Cohen's dz).
12. `independent_mean_interval` — difference of independent sample means.
13. `independent_median_interval` — difference of independent sample medians.
14. `independent_mean_ratio_interval` — right mean divided by left mean.
15. `proportion_interval` — bootstrap binary proportion.
16. `paired_proportion_interval` — paired binary proportion difference.
17. `risk_difference_interval` — independent binary proportion difference.
18. `risk_ratio_interval` — right binary proportion divided by left proportion.
19. `odds_ratio_interval` — right odds divided by left odds.
20. `pearson_interval` — paired Pearson correlation.
21. `auc_interval` — AUC from independently sampled negative and positive scores.
22. `paired_permutation_test` — Monte Carlo sign-flip test for paired mean differences.
23. `independent_permutation_test` — Monte Carlo label-permutation test for mean differences.
24. `benjamini_hochberg` — adjusted p-values in original order.
25. `holm` — Holm adjusted p-values in original order.
26. `bonferroni` — Bonferroni adjusted p-values.
27. `wilson_interval` — Wilson interval for a binomial proportion.

For differences, the direction is **right minus left**. AUC counts a positive
score greater than a negative as one and a tie as one half. Its bootstrap
resamples within the positive and negative groups separately, keeping their
sizes fixed. Binary inputs must be integer 0 or 1, not booleans. All inputs
must be finite, within ±1e100, and each sample must contain at least two values.
Integers must be exactly representable as f64. Missing observations must be
handled explicitly before calling; these functions do not silently omit them.

Bootstrap intervals draw with replacement using `random.Random(seed)`. Paired
operations resample shared positions; independent operations resample each
group separately. Supported interval methods are `percentile` (default) and
`basic`; bounds use nearest-rank bootstrap quantiles. A basic interval can
extend outside a statistic's natural range. The result records estimate,
bounds, seed, sample sizes, confidence, method, RNG and Python runtime. A sample
quantile uses linear interpolation between adjacent sorted values; trimmed mean
removes `floor(n * trim)` values from each end. Bootstrap percentiles have
finite-sample and discrete-data limitations; a nominal confidence level is not
a guarantee of coverage.

If an estimate is undefined for the observed data **or any resample**, the
operation raises `ValueError`; it does not silently discard problematic
resamples. This commonly affects ratios, correlation, Gini, and standardized
effect sizes when a resample has a zero denominator or no variation. Consider
a different prespecified statistic or method rather than ignoring failed
draws. Wilson intervals use a normal quantile and are available when a
bootstrap ratio or proportion interval is unsuitable.

Permutation tests use an absolute two-sided statistic and calculate Monte Carlo
p-values as `(extreme + 1) / (resamples + 1)`. The paired sign-flip test assumes
exchangeability of paired condition labels under its null; the independent test
assumes exchangeable labels between groups. Bootstrap inference also needs a
sampling model appropriate to the experiment. Matching simulation seeds alone
does not prove independence, empirical validity, causality, or the absence of
selection bias. Benjamini–Hochberg requires suitable dependence assumptions for
its usual false-discovery-rate interpretation; Holm and Bonferroni control a
different error criterion. Correct across the full prespecified family of
hypotheses, not only selected significant results.

```python
from tools.experiment import uncertainty_analysis as uncertainty

baseline = [0.2, 0.4, 0.3, 0.5]
treatment = [0.3, 0.5, 0.4, 0.6]
interval = uncertainty.paired_mean_interval(baseline, treatment,
                                            seed=42, resamples=1000)
test = uncertainty.paired_permutation_test(baseline, treatment,
                                           seed=42, resamples=1000)
```

CLI commands use hyphens in place of underscores and read JSON requests from
stdin. For example, `python -m tools.experiment.uncertainty_analysis
paired-mean-interval` accepts `{"left":[1,2,3],"right":[2,3,4],"seed":42}`.
P-value adjustment commands accept `{"values":[0.01,0.1]}`. Outputs are JSON.
The bootstrap and permutation work limit is 2,000,000 sampled values and
100,000 resamples. This is a safeguard, not a runtime guarantee. Exact random
streams are not promised across Python versions. These tools run from the
repository and are not part of the installed Python wheel API.
