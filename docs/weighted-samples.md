# Weighted samples and resampling

`abmseed.weighted_sample.WeightedSample` analyzes bounded weighted scalar
samples, for example particles from a calibration or outcomes from an
importance-sampling experiment. It is part of the Python wheel and needs no
third-party library.

```python
from abmseed.weighted_sample import WeightedSample

sample = WeightedSample([0.1, 0.5, 0.9], [1, 2, 1])
print(sample.mean())                    # 0.5
print(sample.effective_sample_size())   # 2.666...
print(sample.equal_tailed_interval())
indices = sample.systematic_indices(size=100, seed=42)
resampled_values = [sample.values()[i] for i in indices]
```

The constructor copies finite numeric values and finite nonnegative weights;
at least one weight must be positive. The lengths must match and cannot exceed
100,000. `from_log_weights` accepts finite log weights and negative infinity for
zero. Both scale before normalization. Extremely small relative weights can
underflow to zero in double precision. `values`, `normalized_weights`, `count`,
`support_size` and `maximum_weight` expose copies and basic diagnostics.

## Diagnostics

`effective_sample_size` is 1 / sum(normalized weight²), and
`relative_effective_sample_size` divides by the input count, including
zero-weight observations. These are weight-concentration diagnostics, not a
measure of chain autocorrelation. `weight_entropy` uses natural logarithms and
`weight_perplexity` is its exponential.

`mean`, `variance` and `standard_deviation` describe the weighted empirical
probability distribution. `corrected_variance` divides the population variance
by 1 - sum(weight²); it is undefined (`None`) when only one observation has
positive weight. This correction is suited to reliability weights and is not
a frequency-weight correction. `monte_carlo_standard_error` reports
sqrt(population variance / weight ESS), a heuristic for independent weighted
samples, not a valid general uncertainty estimate for correlated MCMC chains,
resampled particles, or arbitrary adaptive importance samplers. Nonrepresentable
variance raises `OverflowError` rather than returning infinity.

`cdf(x)` includes observations equal to x; `survival(x)` uses values strictly
above x. `probability_between` includes both endpoints. `quantile` is the inverse
empirical CDF, with the minimum positive-weight value at zero and maximum at one;
it does not interpolate. `median` and `equal_tailed_interval` use this same
quantile convention. Discrete intervals may have greater mass than requested;
they are descriptive and do not by themselves establish coverage.

## Resampling

`multinomial_indices`, `systematic_indices`, `stratified_indices` and
`residual_indices` return indices into the original observations. The residual
method allocates floor(n * weight) first, then draws the residual multinomially.
Output order follows the algorithms and is not shuffled. Each accepts a count
from 0 to 100,000 and an integer u64 seed. Results repeat for identical inputs,
algorithm, seed and Python random implementation; they are not promised to match
Rust's RNG or future Python implementations. Zero-weight observations are never
selected. The sample is unchanged by resampling. Finite-precision accumulation
can make extremely small positive weights indistinguishable from zero for draws.
