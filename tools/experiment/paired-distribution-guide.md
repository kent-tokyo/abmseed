# Paired holdout distribution diagnostics

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.paired_distribution` analyzes treatment-minus-baseline final
neighbor shares from the existing holdout format. It checks that both candidate
series use the same distinct seeds and excludes pairs with an undefined share.
It complements the existing paired holdout summary with these diagnostics:

1. Minimum and maximum paired difference.
2. Fifth and ninety-fifth percentiles.
3. First and third quartiles.
4. Interquartile range.
5. Population standard deviation.
6. Sample standard deviation.
7. Standard error of the mean.
8. Median absolute deviation from the median.
9. Mean absolute deviation from the mean.
10. Coefficient of variation (population standard deviation divided by absolute mean).
11. Population standardized skewness.
12. Population excess kurtosis.
13. Mean absolute paired difference.
14. Root mean square paired difference.
15. Positive, negative, and zero frequencies.
16. Lag-one correlation across adjacent valid rows.
17. First-half and last-half means and their difference.
18. Fixed-bin histogram over the full possible difference range [-1, 1].
19. Empirical cumulative distribution, grouping ties.
20. Running means by seed, including CSV export.
21. Seeded percentile bootstrap interval for the mean paired difference.
22. Separate baseline, treatment, and joint missing counts.

The report also includes count, mean and median. Quartiles and percentiles use
linear interpolation at `(n - 1) * p`; bootstrap bounds use nearest ranks.
Undefined statistics are `null`: sample standard deviation and standard error
require two observations; skewness and kurtosis require nonzero variance; the
coefficient of variation requires a nonzero mean and a representable result.
Lag correlation requires two nonconstant adjacent pairs. Missing observations
break adjacency; they are not silently compressed across a gap. For odd sample
sizes, the last half contains one extra valid observation. The histogram is
left-closed/right-open except for its final bin, which includes +1.

The bootstrap resamples complete pairs independently with replacement. Its
interval describes variation under an independent, exchangeable-seed model;
it does not account for candidate selection, observed-data uncertainty, model
misspecification, or dependence between seeds. Running means, half shifts, and
lag correlation describe the supplied order, which can be arbitrary: they do
not prove convergence or independence. These diagnostics alone cannot establish
real-world model validity.

Example, after generating `holdout` with the existing holdout workflow:

```python
from tools.experiment.paired_distribution import report, write_running

result = report(holdout, baseline_index=0, treatment_index=1,
                bins=10, seed=42, resamples=1000, confidence=0.95)
print(result['moments'], result['bootstrap'])
with open('running.csv', 'w', newline='', encoding='utf-8') as stream:
    write_running(result, stream)
```

CLI: `python -m tools.experiment.paired_distribution report < request.json`, or
replace `report` with `running-csv`. JSON keys mirror the Python arguments.
The report records the RNG and Python version; exact bootstrap streams are not
promised across different runtimes. To bound work, the bootstrap rejects more
than ten million sampled values. The tool is run from the repository; it is not
part of the installed wheel API.
