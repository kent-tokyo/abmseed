# Simulation time-series analysis

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.series_analysis` works with series from any model. A series is
an array of `{"tick": <u32>, "value": <number or null>}` rows with strictly
increasing ticks. Values must be finite and within ±1e100; `null` means missing.
Functions return new data and do not modify their input.

The module provides 25 operations, available individually in Python and via
CLI. Except where noted, transformed series retain all original ticks:

1. `lag` shifts values by a number of rows.
2. `difference` subtracts the earlier value by row offset.
3. `percent_change` computes `(current / previous - 1) * 100`.
4. `cumulative_sum` computes a compensated sum.
5. `running_mean` computes the mean of observed values so far.
6. `rolling_mean` computes a trailing-window mean.
7. `rolling_stddev` computes a trailing sample standard deviation.
8. `rolling_min` computes a trailing minimum.
9. `rolling_max` computes a trailing maximum.
10. `exponential_mean` applies exponential smoothing to observed values.
11. `minmax` scales observed values to [0, 1].
12. `zscore` standardizes using population standard deviation.
13. `interpolate` linearly fills internal gaps using tick distances.
14. `forward_fill` carries observations forward within a maximum tick gap.
15. `backward_fill` carries observations backward within a maximum tick gap.
16. `resample_last` samples the last row at explicitly requested ticks.
17. `derivative` computes adjacent change divided by tick difference.
18. `cumulative_integral` computes adjacent trapezoidal areas.
19. `crossings` finds adjacent upward and downward threshold arrivals.
20. `peaks` finds strict local maxima.
21. `troughs` finds strict local minima.
22. `autocorrelation` computes Pearson correlation for a row lag.
23. `linear_trend` fits ordinary least squares against ticks.
24. `first_passage` finds the first value at or beyond a threshold.
25. `longest_run` finds the longest consecutive row run at or beyond a threshold.

Lag and window sizes count rows, not elapsed ticks. A rolling window includes
its current row and at most `window - 1` preceding rows; `minimum` sets the
required number of nonmissing values. Rolling standard deviation requires at
least two. `null` values are ignored within a window. Cumulative sums and means
retain earlier state across missing rows but output `null` at those rows;
exponential smoothing similarly retains its previous estimate. Zero variance
makes min-max scaling and z-scores undefined (`null`). Percentage change is
`null` when the previous value is zero, either value is missing, or the result
is not finite.

Interpolation fills gaps only between observations; it does not extrapolate.
Fill operations measure `max_gap` from the original observation, not from a
previously filled row. Resampling takes the latest source *row*, including a
missing row, and returns `null` if it is missing, too old, or does not exist.
A missing value breaks derivative, local extrema, and crossing adjacency.
Integral accumulation skips intervals adjacent to missing values, retaining the
previous accumulated area for later observed segments.

An upward crossing requires previous `< threshold` and current `>= threshold`;
a downward crossing requires previous `> threshold` and current `<= threshold`.
Extrema are strict and exclude endpoints and plateaus. First passage and run
thresholds include equality. A missing value breaks a run; ties between runs
select the earliest. Autocorrelation uses complete pairs at the chosen row lag;
it is undefined for fewer than two pairs or constant pair values. None of
these summaries implies stationarity, statistical significance, causal effects,
or independent observations.

```python
from tools.experiment import series_analysis as series

data = [{'tick': 0, 'value': 0.2}, {'tick': 3, 'value': None},
        {'tick': 7, 'value': 0.8}]
print(series.interpolate(data))
print(series.first_passage(data, threshold=0.5))
```

CLI commands use hyphens instead of underscores and read a JSON object matching
the Python parameters. For example `python -m tools.experiment.series_analysis
rolling-mean` accepts `{"series":[...],"window":3,"minimum":2}`. JSON
parsing rejects duplicate keys and non-finite values. A maximum of 100,000 rows
and 3,000,000 rolling-window row visits limits resource use; these are not
performance guarantees. The standalone tools are run from the repository and
are not included in the installed Python wheel API.
