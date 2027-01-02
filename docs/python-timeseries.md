# Python time-series analysis

`abmseed.timeseries` provides 25 typed helpers for regularly sampled numeric sequences. The calculations are the Rust module `abmseed::timeseries` (crate `abmseed-core`), which Rust programs can call directly.

```python
from abmseed import timeseries as ts

population = [120, 125, 130, 128, 134]
print(ts.difference(population))
print(ts.rolling_mean(population, window=3))
print(ts.autocorrelation(population, lag=1))
```

The functions are:

1. `lag` — shift observations backward in an aligned result.
2. `lead` — shift observations forward in an aligned result.
3. `difference` — difference from an earlier observation at a specified lag.
4. `nth_difference` — repeated first differences of order 1–10.
5. `percent_change` — 100 times the difference divided by the previous value.
6. `log_returns` — natural log of current value divided by its previous value.
7. `cumulative_sum` — running sum.
8. `cumulative_product` — running product.
9. `expanding_mean` — running mean.
10. `rolling_sum` — complete-window sum.
11. `rolling_mean` — complete-window mean.
12. `rolling_variance` — complete-window variance.
13. `rolling_std` — complete-window standard deviation.
14. `rolling_min` — complete-window minimum.
15. `rolling_max` — complete-window maximum.
16. `rolling_median` — complete-window median.
17. `rolling_quantile` — complete-window interpolated quantile.
18. `exponential_moving_average` — recursive exponential mean.
19. `autocovariance` — lagged covariance about the full-series mean.
20. `autocorrelation` — autocovariance divided by lag-zero autocovariance.
21. `cross_correlation` — Pearson correlation of `left[t]` with `right[t + lag]`.
22. `zscore` — standardized values using the full-series mean and SD.
23. `minmax_scale` — rescale the full-series range to `[0, 1]`.
24. `linear_trend` — least-squares intercept and slope over integer sample indices.
25. `detrend_linear` — residuals from that linear trend.

Each input is a nonempty Python list of 1–10,000 finite numbers. Booleans, missing values, non-finite numbers and integer values that cannot be represented exactly as floats are rejected. To use NumPy or Pandas data, explicitly convert a suitable one-dimensional series to a list and handle missing values first. Values have magnitude at most 1e100. Inputs are not modified. No timestamps are inferred; use a regularly sampled sequence or account for irregular time separately.

Lag and lead preserve list length and use `None` as the default fill. Differences, percentage changes and log returns begin with `None` for positions without a predecessor. Percentage change is undefined when the previous value is zero; its denominator retains the previous value's sign. A log return is undefined unless both values are positive. Those positions return `None`; no observations are dropped. Outputs that overflow a Python float or are nonzero but underflow to zero also return `None`.

Rolling functions return `None` until a complete window is available. Windows must be between one and the sequence length, with at most one million values examined across all windows. Rolling quantiles use linear interpolation at `(window - 1) * probability`. Variance and standard deviation accept `ddof=0` (population) or `ddof=1` (sample); a window too short for the requested `ddof` is undefined. Exponential moving average starts at the first observation and applies `alpha * current + (1 - alpha) * previous` with `0 < alpha <= 1`.

Autocovariance uses the full-series mean and divides by `n` by default. With `adjusted=True`, it divides by `n - lag`; the corresponding adjusted autocorrelation can lie outside `[-1, 1]`. Autocorrelation is undefined for a constant series. Cross-correlation computes Pearson correlation over the aligned overlap and is undefined for fewer than two pairs or zero variance. z-scores and min–max scaling return `None` values for a constant series. Trend fitting requires at least two observations and uses indices `0, 1, ...` rather than wall-clock times.

Arithmetic keeps about 32 significant digits and a wide exponent range in the intermediates, which start from the decimal form of each value (`0.1` means one tenth), and returns floats. This reduces cancellation for common large-offset inputs but cannot recover information already lost in a float. A sum whose terms cancel beyond those digits is returned as zero, so a value of 1 is lost next to 1e100. Up to version 0.8.0 the calculations used 450-digit Python decimals; results can differ from that version in the last digits. This module provides descriptive operations, not trend significance tests, confidence intervals or guarantees about stationarity, independence or causality. Preserve the data source, sampling interval and experiment provenance separately.
