# Python inequality and poverty measures

`abmseed.inequality` provides 30 typed operations for nonnegative individual income, wealth or other distributional outcomes. The calculations are the Rust module `abmseed::inequality` (crate `abmseed-core`), which Rust programs can call directly. Every observation has equal population weight; weighted survey estimators and negative wealth or debt are not supported.

```python
from abmseed import inequality

balances = [0, 1, 2, 3]
print(inequality.gini(balances))
print(inequality.lorenz_curve(balances))
print(inequality.poverty_gap(balances, line=2))
print(inequality.theil_decomposition(balances, ['a', 'a', 'b', 'b']))
```

The operations are:

1. `total` — sum of observations.
2. `mean` — arithmetic mean.
3. `median` — linearly interpolated median.
4. `quantile` — linearly interpolated quantile.
5. `variance` — population or sample variance.
6. `standard_deviation` — population or sample standard deviation.
7. `coefficient_of_variation` — population SD divided by mean.
8. `zero_fraction` — fraction of observations equal to zero.
9. `lorenz_curve` — cumulative population and outcome shares.
10. `generalized_lorenz_curve` — cumulative population share and outcome per person.
11. `gini` — uncorrected finite-population Gini coefficient.
12. `hoover` — half the relative mean absolute deviation.
13. `relative_mean_deviation` — mean absolute deviation divided by mean.
14. `theil_t` — Theil T generalized-entropy measure.
15. `mean_log_deviation` — mean log deviation (generalized entropy at zero).
16. `generalized_entropy` — generalized entropy at a supplied order.
17. `atkinson` — Atkinson index at a supplied inequality-aversion parameter.
18. `bottom_share` — share received by a specified bottom population fraction.
19. `top_share` — share received by a specified top population fraction.
20. `palma_ratio` — top 10% share divided by bottom 40% share.
21. `percentile_ratio` — upper quantile divided by lower quantile.
22. `income_range` — maximum minus minimum.
23. `interquantile_range` — upper minus lower quantile.
24. `poverty_count` — number strictly below a positive poverty line.
25. `poverty_headcount` — fraction strictly below the line, FGT(0).
26. `poverty_gap` — mean normalized shortfall, FGT(1).
27. `poverty_gap_squared` — mean squared normalized shortfall, FGT(2).
28. `fgt_index` — Foster–Greer–Thorbecke index for a specified order.
29. `watts_poverty` — mean log shortfall below the line.
30. `theil_decomposition` — Theil T split into within- and between-group components.

Quantiles use linear interpolation at `(n - 1) * probability`. Top and bottom shares sort individuals and use a fractional share of the boundary observation when the requested population fraction does not contain a whole number of people. This convention also determines the Palma ratio. Lorenz points include `(0, 0)` and the cumulative point after each sorted observation. The generalized curve's final y-value is the mean, including when all observations are zero.

Generalized entropy accepts orders from -5 to 5. At order one it uses Theil T, with `0 * ln(0)` treated as zero. At order zero it uses mean log deviation. A zero observation makes order zero or a negative order infinite, represented as `None`. Atkinson accepts epsilon from 0 to 10; for epsilon at least one, a zero observation produces index one when total income is positive, using the limiting convention. The index depends on the chosen inequality-aversion parameter; see the [Atkinson measure discussion](https://www.treasury.govt.nz/publications/wp/role-value-judgements-measuring-inequality-wp-14-13).

FGT measures average normalized shortfalls over the **whole** population; the line itself is not counted as poor. Alpha is limited to `[0, 10]`. The [World Bank description of FGT measures](https://documents1.worldbank.org/curated/en/995451468338078187/pdf/WPS4745.pdf) distinguishes headcount, gap and squared gap. Watts is infinite when a zero observation lies below a positive line and is returned as `None`.

Theil decomposition weights within-group Theil values by each group's outcome share. The between component uses group means relative to the overall mean. A group with zero total has undefined within-group Theil but contributes zero to the within component. Group labels are nonempty strings, aligned by position; at most 100 groups are accepted. The additive interpretation follows the [within/between decomposition](https://journals.sagepub.com/doi/full/10.1177/2378023115627462).

Inputs are nonempty Python lists of at most 10,000 finite, nonnegative numbers of magnitude at most 1e100; booleans are rejected. Variance uses `ddof=0` by default or `ddof=1` for sample variance. Ratios with zero denominators, normalized measures for an all-zero population, infinite results and nonzero results that underflow when converted to float are `None`. No observations are silently removed.

Arithmetic keeps about 32 significant digits and a wide exponent range in the intermediates, which start from the decimal form of each value (`0.1` means one tenth), and returns floats. Integers that a float cannot hold exactly are rounded first. This cannot recover precision lost before the call. Up to version 0.8.0 the calculations used 450-digit Python decimals; results can differ from that version in the last digits. These descriptive measures do not provide confidence intervals, survey weights, causal interpretation, policy recommendations or empirical validity. Preserve the data source, population definition, units and experiment provenance separately.
