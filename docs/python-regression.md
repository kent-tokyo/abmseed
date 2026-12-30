# Regression on experiment results: `abmseed.regression`

Summarizes many simulation runs: which parameter moved an outcome, and by how much. The estimators are the Rust `abmseed-calibration` crate, so no extra Python package is needed. A longer guide in Japanese is [regression.md](regression.md).

```python
import random

from abmseed import regression as reg

r = random.Random(1)
seed_effect = [r.gauss(0, 2) for _ in range(20)]
rows = []
for price in (1.0, 2.0, 3.0, 4.0):
    for policy in ("none", "subsidy"):
        for seed in range(20):
            sales = 30 - 4 * price + (5 if policy == "subsidy" else 0) + seed_effect[seed] + r.gauss(0, 1)
            rows.append({"seed": seed, "price": price, "policy": policy, "sales": sales,
                         "low_sales": sales + r.gauss(0, 3) < 20})

fit = reg.ols(rows, "sales", ["price", reg.dummies("policy", base="none")], fixed_effects="seed")
for line in fit.table():
    print(line)
print(fit.marginal_effect("price", rows))
print(reg.logit(rows, "low_sales", ["price"], cluster="seed").odds_ratios)
print(reg.partial_correlation(rows, "price", "sales", rank=True))
```

`rows` is a list of dictionaries, one per observation (such as `experiment.DataCollector.model_rows()`), or an `abmseed.table.Table`.

## Functions

| Function | Returns |
| --- | --- |
| `ols(rows, outcome, terms, *, fixed_effects=None, cluster=None, covariance=None, confidence=0.95)` | least squares with an intercept, or one intercept per `fixed_effects` group; `Regression` |
| `logit(rows, outcome, terms, *, cluster=None, covariance=None, confidence=0.95)` | logistic regression of a 0/1 outcome; `Regression` |
| `partial_correlation(rows, x, y, controls=(), *, rank=False)` | correlation of `x` and `y` with the controls' linear effect removed; `rank=True` gives the PRCC; `Correlation` |

`covariance` is `"hc1"` (robust to unequal variance, the default), `"classical"`, or `"cluster"` (the default when `cluster` is given).

## Terms

| Term | Columns |
| --- | --- |
| `"x"` | x |
| `square("x")`, `log("x")` | x², ln x (x must be positive) |
| `dummies("kind", base=None)` | one 0/1 column per level except the base (default: the smallest) |
| `interaction(a, b)` | products of the columns of two terms; add `a` and `b` too to keep their own effects |

Formula strings such as `y ~ x` are not accepted.

## Results

`Regression` has `names`, `coefficients`, `std_errors`, `p_values`, `intervals`, `covariance`, `n`, `df`, `r_squared` (within groups with fixed effects; McFadden's for a logit), `adj_r_squared`, `slopes_test`, `vif`, `log_likelihood` and `odds_ratios`, and the methods `table()`, `predict(rows)`, `marginal_effect(name, rows)` and `test(names)` (a joint Wald test).

## Limits and errors

- Up to 100,000 observations and 64 columns. Values must be finite with magnitude at most 1e100; missing values are errors.
- A constant or collinear column is an error that names the column. No column is dropped silently.
- A logit whose outcome is perfectly separated by a term is an error, because no finite estimate exists.
- No ordered or multinomial logit, probit or instrumental variables.
- Robust logit errors are multiplied by n/(n−k), which statsmodels' `Logit` does not do.

Correlation is not causation. In a simulation where you assign a parameter independently of everything else, its coefficient is a causal effect inside the model, over the range you tried.

[`scripts/check-regression-statsmodels.py`](../scripts/check-regression-statsmodels.py) compares the results with statsmodels, SciPy and NIST reference values in CI.
