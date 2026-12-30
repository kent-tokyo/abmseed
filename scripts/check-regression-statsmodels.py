#!/usr/bin/env python3
"""Compare abmseed.regression with statsmodels, SciPy and NIST on many data sets.

tests/regression.rs pins one statsmodels data set; this checks the installed
wheel against independent implementations. Needs numpy, scipy==1.18.1 and
statsmodels==0.15.0.
"""
import math

import numpy as np
import statsmodels.api as sm
from scipy import stats

from abmseed import regression as reg


def close(got, expected, what, tolerance=1e-7):
    got, expected = np.asarray(got, float), np.asarray(expected, float)
    if got.shape != expected.shape or not np.all(
            np.abs(got - expected) <= tolerance * np.maximum(1.0, np.abs(expected))):
        raise AssertionError(f"{what}: abmseed {got}, reference {expected}")


def same(fit, names, params, errors, p_values, what):
    close([fit.coefficients[n] for n in names], params, f"{what} coefficients")
    close([fit.std_errors[n] for n in names], errors, f"{what} standard errors")
    close([fit.p_values[n] for n in names], p_values, f"{what} p values", 1e-6)


def rows_of(**columns):
    return [dict(zip(columns, values)) for values in zip(*(list(c) for c in columns.values()))]


def joint(fit, result, names, what, *, logit_factor=None):
    """A joint Wald test of the last len(names) design columns."""
    ours = fit.test(names)
    size = len(result.params)
    restriction = np.eye(size)[size - len(names):]
    if logit_factor is None:
        theirs = result.f_test(restriction)
        close([ours.statistic, ours.p_value, ours.df1, ours.df2],
              [float(theirs.fvalue), float(theirs.pvalue), len(names), theirs.df_denom],
              f"{what} F test", 1e-6)
    else:
        chi = float(result.wald_test(restriction, use_f=False, scalar=True).statistic) / logit_factor
        close([ours.statistic, ours.p_value, ours.df1],
              [chi, stats.chi2.sf(chi, len(names)), len(names)], f"{what} chi-square test", 1e-6)
        assert ours.df2 is None


def linear_and_logit(seed):
    """Random data with dummies, an interaction, a square and a logarithm."""
    rng = np.random.default_rng(seed)
    n = int(rng.integers(60, 400))
    x = rng.normal(float(rng.uniform(-3, 3)), float(rng.uniform(0.5, 3)), n)
    z = rng.uniform(1, 50, n)
    kind = rng.integers(0, 3, n)
    cluster = rng.integers(0, 25, n)
    d1, d2 = (kind == 1).astype(float), (kind == 2).astype(float)
    columns = [np.ones(n), x, x * x, np.log(z), d1, d2, x * d1, x * d2]
    names = ["intercept", "x", "x^2", "log(z)", "kind[1]", "kind[2]", "kind[1]:x", "kind[2]:x"]
    design = np.column_stack(columns)
    y = design @ rng.normal(0, 1, len(columns)) + rng.normal(0, 1 + 0.3 * np.abs(x), n)
    latent = -0.5 + 0.6 * x - 0.3 * np.log(z) + 0.8 * d1
    b = (rng.uniform(size=n) < 1 / (1 + np.exp(-latent))).astype(int)
    rows = rows_of(x=x.tolist(), z=z.tolist(), kind=kind.tolist(), y=y.tolist(), b=b.tolist(),
                   c=cluster.tolist())
    terms = ["x", reg.square("x"), reg.log("z"), reg.dummies("kind"),
             reg.interaction(reg.dummies("kind"), "x")]
    tested = names[-2:]
    groups = {"groups": cluster}

    ols, logit = sm.OLS(y, design), sm.Logit(b, design)
    for label, ours, result in (
            ("classical", reg.ols(rows, "y", terms, covariance="classical"), ols.fit()),
            ("hc1", reg.ols(rows, "y", terms), ols.fit(cov_type="HC1", use_t=True)),
            ("cluster", reg.ols(rows, "y", terms, cluster="c"),
             ols.fit(cov_type="cluster", cov_kwds=groups, use_t=True))):
        what = f"seed {seed} ols {label}"
        assert ours.names == names
        same(ours, names, result.params, result.bse, result.pvalues, what)
        joint(ours, result, tested, what)

    exact = dict(disp=0, tol=1e-12, method="newton", maxiter=100)
    factor = n / (n - len(columns))
    for label, ours, result, scale in (
            ("classical", reg.logit(rows, "b", terms, covariance="classical"),
             logit.fit(**exact), 1.0),
            # statsmodels leaves the n / (n - k) factor out of robust logit errors.
            ("hc1", reg.logit(rows, "b", terms), logit.fit(cov_type="HC0", **exact), factor),
            ("cluster", reg.logit(rows, "b", terms, cluster="c"),
             logit.fit(cov_type="cluster", cov_kwds=groups, **exact), 1.0)):
        what = f"seed {seed} logit {label}"
        errors = result.bse * scale ** 0.5
        same(ours, names, result.params, errors,
             2 * stats.norm.sf(np.abs(result.params / errors)), what)
        joint(ours, result, tested, what, logit_factor=scale)


def panel(seed):
    """An unbalanced region-by-quarter panel with region effects and time dummies."""
    rng = np.random.default_rng(1000 + seed)
    regions, quarters = 8, 12
    region, quarter = (a.ravel() for a in np.meshgrid(np.arange(regions), np.arange(quarters)))
    keep = rng.uniform(size=region.size) < 0.85
    region, quarter = region[keep], quarter[keep]
    n = region.size
    x = rng.normal(0, 1, n) + 0.4 * region
    w = rng.normal(0, 1, n) + 0.2 * quarter
    y = 1.5 * x - 0.7 * w + rng.normal(0, 3, regions)[region] + 0.3 * quarter + rng.normal(0, 1, n)
    rows = rows_of(x=x.tolist(), w=w.tolist(), y=y.tolist(), r=region.tolist(), q=quarter.tolist())
    terms = [reg.dummies("q"), "x", "w"]
    names = [f"q[{t}]" for t in range(1, quarters)] + ["x", "w"]
    slopes = np.column_stack([(quarter == t).astype(float) for t in range(1, quarters)] + [x, w])
    k = slopes.shape[1]
    dummies = np.column_stack([(region == g).astype(float) for g in range(regions)])
    full = sm.OLS(y, np.column_stack([slopes, dummies]))
    for label, ours, result in (
            ("classical", reg.ols(rows, "y", terms, fixed_effects="r", covariance="classical"),
             full.fit()),
            ("hc1", reg.ols(rows, "y", terms, fixed_effects="r"),
             full.fit(cov_type="HC1", use_t=True))):
        what = f"panel {seed} {label}"
        same(ours, names, result.params[:k], result.bse[:k], result.pvalues[:k], what)
    # Clustered on the fixed effect: the degrees of freedom count the slopes and
    # one constant, not every region (as in Stata and linearmodels).
    means = dummies / dummies.sum(axis=0)
    within = lambda v: v - dummies @ (means.T @ v)
    result = sm.OLS(within(y), within(slopes)).fit(
        cov_type="cluster", cov_kwds={"groups": region}, use_t=True)
    errors = result.bse * ((n - k) / (n - k - 1)) ** 0.5
    ours = reg.ols(rows, "y", terms, fixed_effects="r", cluster="r")
    same(ours, names, result.params, errors,
         2 * stats.t.sf(np.abs(result.params / errors), regions - 1), f"panel {seed} cluster")


def partial(seed):
    rng = np.random.default_rng(2000 + seed)
    n = int(rng.integers(20, 300))
    controls = rng.normal(0, 1, (n, int(rng.integers(0, 5))))
    a = controls.sum(axis=1) + rng.normal(0, 1, n)
    b = 0.5 * a + controls.sum(axis=1) ** 2 + rng.normal(0, 1, n)
    if seed % 2:
        a, b = np.round(a), np.round(b)  # ties for the ranks
    k = controls.shape[1]
    columns = {"a": a.tolist(), "b": b.tolist()} | {
        f"c{i}": controls[:, i].tolist() for i in range(k)}
    for rank in (False, True):
        data = np.column_stack([a, b, controls])
        if rank:
            data = stats.rankdata(data, axis=0)
        # The inverse of the correlation matrix, instead of residuals.
        inverse = np.linalg.inv(np.corrcoef(data, rowvar=False))
        r = -inverse[0, 1] / math.sqrt(inverse[0, 0] * inverse[1, 1])
        df = n - k - 2
        p = 2 * stats.t.sf(abs(r) * math.sqrt(df / (1 - r * r)), df)
        ours = reg.partial_correlation(rows_of(**columns), "a", "b",
                                       [f"c{i}" for i in range(k)], rank=rank)
        close([ours.correlation, ours.df, ours.n], [r, df, n], f"partial {seed} rank={rank}")
        close(ours.p_value, p, f"partial {seed} rank={rank} p", 1e-6)


def digits(got, certified):
    """Correct significant digits of the worst value."""
    worst = max(abs(g - c) / abs(c) for g, c in zip(got, certified))
    return 15.0 if worst == 0 else min(15.0, -math.log10(worst))


def nist():
    """Ill-conditioned NIST StRD linear problems with certified answers."""
    data = sm.datasets.longley.load_pandas()
    names = ["GNPDEFL", "GNP", "UNEMP", "ARMED", "POP", "YEAR"]
    rows = rows_of(y=data.endog.tolist(), **{v: data.exog[v].tolist() for v in names})
    fit = reg.ols(rows, "y", names, covariance="classical")
    certified = [-3482258.63459582, 15.0618722713733, -0.0358191792925910, -2.02022980381683,
                 -1.03322686717359, -0.0511041056535807, 1829.15146461355]
    errors = [890420.383607373, 84.9149257747669, 0.0334910077722432, 0.488399681651699,
              0.214274163161675, 0.226073200069370, 455.478499142212]
    order = ["intercept", *names]
    results = {"Longley coefficients": digits([fit.coefficients[n] for n in order], certified),
               "Longley standard errors": digits([fit.std_errors[n] for n in order], errors)}
    for label, base in (("Wampler1", 1.0), ("Wampler2", 0.1)):
        x = [float(i) for i in range(21)]
        y = [sum((base * v) ** p for p in range(6)) for v in x]
        powers = [f"x{p}" for p in range(1, 6)]
        rows = rows_of(y=y, **{f"x{p}": [v ** p for v in x] for p in range(1, 6)})
        fit = reg.ols(rows, "y", powers, covariance="classical")
        results[f"{label} coefficients"] = digits(
            [fit.coefficients[n] for n in ["intercept", *powers]], [base ** p for p in range(6)])
    for label, correct in results.items():
        print(f"{label}: {correct:.1f} correct digits")
        assert correct >= 7, label


def separation():
    x = [float(v) for v in range(12)]
    complete = [int(v >= 6) for v in x]
    quasi = [int(v > 5) for v in x]
    for name, values, outcome in (
            ("complete", x, complete),
            ("quasi-complete", [*x, 5.0], [*quasi, 1]),
            ("a level with one outcome", [0.0] * 6 + [1.0] * 6, [0, 1, 0, 1, 0, 1] + [1] * 6)):
        try:
            reg.logit(rows_of(x=values, y=outcome), "y", ["x"])
        except ValueError:
            continue
        raise AssertionError(f"logit accepted {name} separation")
    # Nearly separated data still has an estimate.
    nearly = complete.copy()
    nearly[5], nearly[6] = 1, 0
    ours = reg.logit(rows_of(x=x, y=nearly), "y", ["x"], covariance="classical")
    result = sm.Logit(nearly, sm.add_constant(np.array(x))).fit(disp=0, tol=1e-12, method="newton")
    same(ours, ["intercept", "x"], result.params, result.bse, result.pvalues, "near separation")


def main():
    for seed in range(40):
        linear_and_logit(seed)
    for seed in range(10):
        panel(seed)
    for seed in range(60):
        partial(seed)
    nist()
    separation()
    print("regression matches statsmodels, SciPy and NIST")


if __name__ == "__main__":
    main()
