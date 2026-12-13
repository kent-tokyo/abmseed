# Paired holdout diagnostics

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.holdout_diagnostics` describes differences between two candidates produced by `tools.experiment.holdout`. It matches outcomes by the existing seed order, uses `same_neighbor_share`, and defines each difference as treatment minus baseline. Only pairs with both shares present contribute to the statistics. The report provides pair and missing counts, means, difference extrema, interpolated quartiles, median, sample standard deviation, standard error, median absolute deviation, mean absolute and root mean square differences, higher/lower/equal counts, higher fraction, and paired Pearson correlation.

The input object contains `holdout`, `baseline_index`, and `treatment_index`:

```sh
python -m tools.experiment.holdout_diagnostics report < specification.json > diagnostics.json
python -m tools.experiment.holdout_diagnostics csv < specification.json > paired-shares.csv
```

Python callers can use `report`, `paired_rows`, or `write_rows`. The CSV keeps the input seed order and uses empty cells for missing values. The tool rejects duplicated, noncanonical or unmatched seeds, duplicate candidate IDs, and shares outside [0, 1].

Quartiles use linear interpolation at positions `(n - 1) * p` in the sorted paired differences. Standard deviation uses `n - 1`; it and the standard error are null with fewer than two complete pairs. Correlation is null when fewer than two pairs are complete or either series is constant. Other distribution statistics are null when no pairs are complete. Counts always remain available. Missing counts overlap: `both_missing` is included in each individual missing count.

These are descriptive statistics for the specified simulation seeds, not an inferential test, a confidence interval, or evidence of fit to real observations. Higher values are reported by direction without assuming whether higher is better. For a bootstrap interval, use the separate `holdout_interval` tool. Do not treat duplicate seeds as independent observations.

Bootstrap requests are limited to 100,000 resamples and 10,000,000 sampled values. Requests exceeding either limit fail before resampling; this bound does not eliminate the cost of validating or replaying the input record.

Root mean square differences use scaled values to preserve representable results for very small differences.
