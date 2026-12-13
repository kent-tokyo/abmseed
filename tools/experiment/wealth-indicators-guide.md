# Wealth and poverty indicators

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.wealth_indicators` analyzes an array of nonnegative integer
agent balances. The `from_exchange(record, offset)` adapter reads a sampled
balance array from a checked Exchange experiment; the other functions also
accept an explicitly supplied array. They describe the recorded population, not
a representative empirical sample or evidence of causality.

There are 25 individually callable indicators and analyses:

1. `mean_absolute_deviation` — mean absolute deviation from the mean.
2. `median_absolute_deviation` — median absolute deviation from the median.
3. `interquartile_range` — interpolated 75th minus 25th percentile.
4. `population_stddev` — population standard deviation.
5. `coefficient_of_variation` — population standard deviation divided by mean.
6. `relative_mean_deviation` — mean absolute deviation divided by mean.
7. `gini_coefficient` — pairwise-equivalent Gini coefficient.
8. `hoover_index` — half the relative mean deviation.
9. `theil_t` — wealth-weighted Theil T inequality.
10. `mean_log_deviation` — generalized entropy at zero.
11. `atkinson_index` — Atkinson inequality with a specified aversion parameter.
12. `generalized_entropy_2` — half the squared coefficient of variation.
13. `jain_fairness` — squared sum divided by population times sum of squares.
14. `poverty_headcount` — fraction strictly below a supplied line.
15. `poverty_gap` — mean proportional shortfall from that line.
16. `poverty_severity` — mean squared proportional shortfall.
17. `watts_poverty_index` — mean log shortfall for balances below the line.
18. `sen_poverty_index` — headcount × (mean poverty gap among poor + remaining fraction × poor-group Gini).
19. `percentile_ratio` — upper percentile divided by lower percentile.
20. `palma_ratio` — top 10% wealth divided by bottom 40% wealth.
21. `median_to_mean_ratio` — median divided by mean.
22. `sen_social_welfare` — mean multiplied by one minus Gini.
23. `shannon_wealth_entropy` — Shannon entropy of wealth shares, using natural logarithms.
24. `effective_wealth_holders` — exponential of wealth-share entropy.
25. `theil_decomposition` — Theil T split into within- and between-group contributions.

All functions reject empty arrays, booleans, negative or noninteger balances,
balances above 2⁵³ and arrays longer than 100,000 agents. The native Exchange
model conserves positive total wealth, but standalone arrays can contain all
zeros. Metrics requiring a positive mean or total return `null`/`None` for such
arrays. Mean log deviation is undefined if any balance is zero. The Watts
index is undefined when any poor agent has zero balance. Atkinson returns one
for zero balances when epsilon is at least one, provided total wealth is
positive; its supported epsilon range is 1e-9 through 2. Poverty lines must be
positive. Percentile ratios return null when the lower percentile is zero.

Percentiles use linear interpolation at `(n - 1) × p`. The Palma ratio uses
fractional weighting when a 10% or 40% population boundary falls inside an
agent's rank interval, rather than rounding to a whole number of agents. The
Sen poverty index uses `H × (I + (1 - I) × G_poor)` with the population Gini
of the poor; when all poor balances are zero, `G_poor` is treated as zero.
Theil decomposition uses exact group labels in a caller-supplied parallel
array. Its total and within/between values are descriptive, and do not imply
that group membership caused the differences. Floating-point rounding can
produce slight differences between the total and the sum of group rows.

```python
from tools.experiment import wealth_indicators as wealth

balances = wealth.from_exchange(exchange_record, offset=10)
print(wealth.gini_coefficient(balances))
print(wealth.atkinson_index(balances, epsilon=0.5))
print(wealth.poverty_gap(balances, line=5))
```

CLI operation names replace underscores with hyphens and read a JSON request
such as `{"values":[1,2,3],"line":2}` for `poverty-gap`. Use `{"record":
<exchange-record>,"offset":10}` for `from-exchange`. Output is JSON and
undefined values are null. Exchange record queries verify and replay the source
experiment, which can be expensive. These indicators describe numerical
balances; they do not establish real-world income, a defensible poverty line,
statistical uncertainty or model validity.
