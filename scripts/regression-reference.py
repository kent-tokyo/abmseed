#!/usr/bin/env python3
"""Regenerate the statsmodels reference values of tests/regression.rs.

Usage: python scripts/regression-reference.py \
    > crates/abmseed-calibration/tests/regression_reference.json
Needs numpy and statsmodels (values were made with statsmodels 0.15).
"""
import json
import sys

import numpy as np
import statsmodels.api as sm
from scipy import stats

rng = np.random.default_rng(1)
n, groups = 120, 12
group = np.arange(n) % groups
x = rng.normal(5, 2, n)
w = rng.uniform(0, 100, n) + 3 * x
effect = rng.normal(0, 3, groups)[group]
y = 2 + 0.7 * x - 0.02 * w + effect + rng.normal(0, 0.5 + 0.2 * x.clip(0), n)
b = (rng.uniform(size=n) < 1 / (1 + np.exp(-(-1 + 0.5 * x - 0.02 * w)))).astype(float)
design = sm.add_constant(np.column_stack([x, w]))


def pack(result):
    return {"coefficients": result.params.tolist(), "std_errors": result.bse.tolist(),
            "p_values": result.pvalues.tolist()}


ols = sm.OLS(y, design)
classical = ols.fit()
lsdv = sm.OLS(y, np.column_stack(
    [x, w] + [(group == g).astype(float) for g in range(groups)]))
logit = sm.Logit(b, design)
cluster = {"groups": group}


def scaled(result, factor):
    """statsmodels leaves out the n / (n - k) factor for robust logit errors."""
    error = result.bse * factor ** 0.5
    return {"coefficients": result.params.tolist(), "std_errors": error.tolist(),
            "p_values": (2 * stats.norm.sf(np.abs(result.params / error))).tolist()}


json.dump({
    "x": x.tolist(), "w": w.tolist(), "y": y.tolist(), "b": b.tolist(),
    "group": group.tolist(),
    "ols_classical": pack(classical) | {
        "r_squared": classical.rsquared, "adj_r_squared": classical.rsquared_adj,
        "f": float(classical.fvalue), "f_p": float(classical.f_pvalue)},
    "ols_hc1": pack(ols.fit(cov_type="HC1", use_t=True)),
    "ols_cluster": pack(ols.fit(cov_type="cluster", cov_kwds=cluster, use_t=True)),
    "fixed_classical": pack(lsdv.fit()),
    "fixed_hc1": pack(lsdv.fit(cov_type="HC1", use_t=True)),
    "logit_classical": pack(logit.fit(disp=0, tol=1e-12, method="newton")) | {
        "r_squared": logit.fit(disp=0).prsquared},
    "logit_hc1": scaled(logit.fit(disp=0, tol=1e-12, method="newton", cov_type="HC0"),
                        n / (n - 3)),
    "logit_cluster": pack(logit.fit(disp=0, tol=1e-12, method="newton",
                                    cov_type="cluster", cov_kwds=cluster)),
}, sys.stdout)
print()
