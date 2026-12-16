# Hypothesis tests for simulation experiments

This optional repository tool wraps SciPy's statistical tests for small experiment workflows. Install a compatible SciPy version separately, for example `python -m pip install scipy`. It is not included in the currently published abmseed wheel. The implementation was tested locally with SciPy 1.17.1. SciPy is imported only when a test is called; multiple-testing corrections use the Python standard library.

```python
from tools.experiment.scipy_hypothesis import paired_t, adjust_pvalues

result = paired_t([1, 3, 4, 8], [2, 5, 7, 9], alternative='less')
adjusted = adjust_pvalues([result['pvalue'], 0.03], 'holm')
```

Every test returns `{'statistic': ..., 'pvalue': ...}`. The statistic has the meaning given by the SciPy test; compare statistics across tests only when their definitions agree. The 20 supported tests are:

| Function | Design and method |
| --- | --- |
| `one_sample_t` | One-sample Student t test |
| `welch_t` | Independent samples, unequal-variance t test |
| `paired_t` | Paired t test using x − y |
| `one_way_anova` | Independent-group classical one-way ANOVA |
| `kruskal_wallis` | Independent-group rank test |
| `mann_whitney` | Independent samples, asymptotic rank test |
| `wilcoxon_signed_rank` | Paired samples, normal approximation, SciPy's default zero handling |
| `kolmogorov_smirnov_two_sample` | Independent samples, asymptotic two-sample KS test |
| `shapiro_wilk` | Normality test, restricted here to 3–5,000 samples |
| `dagostino_pearson` | Normality test with at least eight samples |
| `pearson_test` | Linear correlation test |
| `spearman_test` | Rank-correlation test |
| `kendall_test` | Kendall tau correlation test |
| `levene_median` | Median-centered Levene variance test |
| `bartlett_variance` | Bartlett variance test |
| `fligner_variance` | Median-centered Fligner variance test |
| `friedman_repeated` | Paired repeated-measures rank test, at least three groups |
| `binomial_test` | Exact binomial test |
| `chi_square_independence` | Contingency-table independence, without Yates correction |
| `fisher_exact` | Exact 2×2 table test |

For Fisher's exact test, an infinite odds ratio is returned as `None` while its finite p-value is retained. Other undefined or non-finite test outputs raise `ValueError`. One-sided alternatives use SciPy's conventions for the individual test, including its distribution-function ordering for the KS test. Asymptotic methods can be inaccurate for small samples or ties; chi-square tests also require suitable expected counts. Normality, independence, experimental design, selection and multiple-comparison assumptions must be assessed for each analysis. A p-value alone does not establish a causal effect or validate a model.

`adjust_pvalues` supports Bonferroni, Holm and Benjamini–Hochberg corrections, preserves input order and expects the complete family of tests. Benjamini–Hochberg requires its standard dependence assumptions. Inputs are Python lists or tuples of finite numbers, with no implicit dropping of missing pairs. Paired samples must be equal-length and kept in corresponding order. Integers that cannot be represented exactly as floating point are rejected. Each sample and the combined group data are limited to 100,000 observations.

Run `python -m unittest discover -s tests/experiment -p test_scipy_hypothesis.py` in an environment with SciPy. The fixed numerical test cases are skipped when SciPy is unavailable; correction tests run without it.
