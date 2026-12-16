# Compare experiment outcomes with effect sizes

`tools.experiment.effect_sizes` reports descriptive differences between experiment outcomes. The tool is available from the repository, not from the published Python wheel. Every difference uses **B minus A**. Functions taking paired samples match observations by list position; the caller must align seed, individual or other pairing keys before calling them.

```python
from tools.experiment import effect_sizes as effects

a = [10, 12, 15, 11]
b = [11, 14, 14, 13]
print(effects.paired_mean_difference(a, b))
print(effects.paired_dz(a, b))
print(effects.probability_superiority(a, b))  # treats groups as independent
```

The 28 operations are:

1. `mean_difference` — difference of independent group means.
2. `paired_mean_difference` — mean of paired differences.
3. `median_difference` — difference of group medians.
4. `paired_median_difference` — median of paired differences.
5. `cohens_d` — mean difference divided by pooled sample SD.
6. `hedges_g` — pooled d multiplied by the normal-theory small-sample correction J.
7. `glass_delta` — mean difference divided by baseline A's sample SD.
8. `unpooled_d` — mean difference divided by `sqrt((var_A + var_B) / 2)`.
9. `paired_dz` — mean paired difference divided by its sample SD.
10. `paired_dav` — paired mean difference divided by `sqrt((var_A + var_B) / 2)`.
11. `paired_drm` — dz adjusted by `sqrt(2 * (1 - r))`, using paired Pearson r.
12. `paired_hedges_gz` — paired dz multiplied by J using `n - 1` degrees of freedom.
13. `paired_hedges_gav` — paired dav multiplied by J using `n - 1` degrees of freedom.
14. `trimmed_mean_difference` — difference of symmetrically trimmed group means.
15. `robust_median_difference` — median difference divided by 1.4826 times the mean of the group MADs.
16. `probability_superiority` — fraction of independent pairs where B exceeds A, with half credit for ties.
17. `cliffs_delta` — independent probability of B greater than A minus probability of B less than A.
18. `paired_probability_superiority` — corresponding fraction within matched pairs, with half credit for ties.
19. `signed_rank_biserial` — signed-rank effect of paired differences, excluding zeros and averaging tied ranks.
20. `ks_distance` — maximum absolute difference between the two empirical CDFs.
21. `eta_squared` — between-group sum of squares divided by total sum of squares.
22. `omega_squared` — one-way omega squared, with negative estimates truncated to zero.
23. `cohens_f` — square root of between-group sum of squares divided by within-group sum of squares.
24. `hodges_lehmann_independent` — median of every B-minus-A cross-group difference.
25. `hodges_lehmann_paired` — median of Walsh averages of paired differences.
26. `median_ratio` — median B divided by median A.
27. `geometric_mean_ratio` — geometric mean B divided by geometric mean A.
28. `quantile_difference` — difference of linearly interpolated group quantiles.

Independent groups need not have equal sizes. Standard deviations use `n - 1`; standardization requires at least two values in each group. The paired J-adjusted variants require at least three pairs. J is calculated from the gamma ratio, not the common approximation. The two paired J-adjusted versions are explicit conventions: the adjustment alone does not establish unbiasedness for all designs. Different paired standardizers answer different questions and should not be combined as interchangeable estimates. See the [effectsize repeated-measures documentation](https://search.r-project.org/CRAN/refmans/effectsize/help/repeated_measures_d.html) and [Lakens' effect-size primer](https://pmc.ncbi.nlm.nih.gov/articles/PMC3840331/).

Trimmed means remove `floor(fraction * n)` values from each tail separately, where the fraction is in `[0, 0.5)`. MAD means median absolute deviation about each group's median; the 1.4826 factor is a normal-consistency convention. Quantiles use linear interpolation at `(n - 1) * q`. Probability of superiority is descriptive for the supplied samples and is not automatically a probability about future independent individuals. KS distance is a distance, not a p-value.

Zero denominators, constant samples, an all-zero signed-rank comparison, `paired_drm` with undefined or perfect positive correlation, and infinite or unrepresentable outputs return `None`. Constant groups can make eta, omega or f undefined; omega additionally needs positive within-group degrees of freedom. Geometric mean ratios require strictly positive values. No missing values are dropped: non-finite, malformed and out-of-range inputs raise errors.

Each group can contain at most 5,000 observations; ANOVA accepts at most 100 groups and 10,000 observations in total. Hodges–Lehmann calculations are capped at 100,000 pairs. Decimal intermediates use 450-digit precision initialized from Python values' decimal representations, then return Python floats; this cannot restore precision lost before input. The geometric ratio uses logarithms and is approximate. Preserve data provenance and report uncertainty and study design separately; effect sizes alone do not establish causal effects or statistical significance.
