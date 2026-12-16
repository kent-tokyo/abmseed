# Python diversity and composition analysis

`abmseed.diversity` provides 29 typed, standard-library measures for nonnegative category abundances. It ships in the Python wheel and can summarize, for example, strategy or agent-type counts. It does not infer category labels: positions must correspond to the same categories when comparing vectors.

```python
from abmseed import diversity

baseline = [20, 10, 0]
treatment = [10, 10, 10]
print(diversity.richness(baseline))
print(diversity.shannon_effective(treatment))
print(diversity.bray_curtis(baseline, treatment))
```

Single-vector measures:

1. `richness` — number of categories with positive abundance.
2. `relative_abundances` — abundances normalized to sum to one.
3. `shannon_entropy` — Shannon entropy using natural logarithms.
4. `shannon_effective` — exponential of Shannon entropy.
5. `pielou_evenness` — Shannon entropy divided by log richness.
6. `simpson_concentration` — sum of squared relative abundances.
7. `gini_simpson` — one minus Simpson concentration.
8. `inverse_simpson` — reciprocal Simpson concentration.
9. `berger_parker` — largest relative abundance.
10. `inverse_berger_parker` — reciprocal largest relative abundance.
11. `hill_number` — Hill diversity of order `q`.
12. `renyi_entropy` — Rényi entropy of order `q`.
13. `tsallis_entropy` — Tsallis entropy of order `q`.
14. `margalef_index` — `(richness - 1) / ln(total)` for integer counts.
15. `menhinick_index` — `richness / sqrt(total)` for integer counts.
16. `unbiased_gini_simpson` — finite-sample correction for integer counts.
17. `miller_madow_entropy` — Shannon entropy plus `(richness - 1) / (2 * total)` for integer counts.
18. `chao1` — abundance-based richness estimate from singleton and doubleton counts.

Two-vector measures:

19. `shared_richness` — number of categories present in both vectors.
20. `jaccard_similarity` — presence/absence intersection divided by union.
21. `sorensen_similarity` — twice the shared richness divided by the sum of richnesses.
22. `bray_curtis` — absolute abundance differences divided by total abundance in both vectors.
23. `hellinger_distance` — Euclidean distance of square-root normalized abundances divided by `sqrt(2)`.
24. `jensen_shannon_divergence` — symmetric divergence using natural logarithms.
25. `jensen_shannon_distance` — square root of that divergence.
26. `kullback_leibler` — directional divergence `left || right` using natural logarithms.
27. `overlap_coefficient` — sum of the smaller normalized abundance in each category.
28. `cosine_similarity` — cosine similarity of raw abundance vectors.
29. `aitchison_distance` — Euclidean distance between centered log-ratio compositions.

Hill, Rényi and Tsallis orders are limited to `[0, 10]`. Order one uses the Shannon limit; order zero counts only categories with positive abundance. Hill numbers are effective category counts, while the entropy functions use their stated scales. Pielou evenness is undefined when richness is less than two.

Count-based estimators require nonnegative integer counts totaling at most 1e12. Chao1 uses `S + f1² / (2*f2)` when doubletons exist and `S + f1*(f1-1)/2` otherwise, where `S` is observed richness and `f1`/`f2` are singleton/doubleton category counts. This is a particular Chao1 convention; its interpretation depends on the sampling design and detection assumptions. See the [formula and assumptions](https://www.mdpi.com/2227-7390/11/17/3775).

Each input is a nonempty Python list of at most 10,000 finite, nonnegative numbers, with individual magnitude at most 1e100. Booleans and missing values are rejected. Pairwise functions require equal-length aligned lists. Empty populations have richness zero; normalized measures that require a positive total return `None`. Presence/absence similarity is undefined when both sets are empty. KL returns `None` when its mathematical result is infinite because the right composition assigns zero to a positive left category. Aitchison distance requires all values strictly positive and does not add pseudocounts; it is computed from centered log ratios. See the [centered-log-ratio distance definition](https://bio-datascience.github.io/ahbd/chapters/04-distances-dimensionality-reduction-embeddings.html).

Inputs are not modified. Decimal intermediates use 450-digit precision initialized from the Python values' decimal representations, then results are returned as Python floats. A nonzero result too small to represent as a float is `None`; this can include a very small entry in `relative_abundances`. High precision and logarithms may be costly for large vectors. No function establishes significance, independence, ecological validity or causality; select measures and preserve category definitions, sampling method and experiment provenance separately.
