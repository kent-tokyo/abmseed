#!/usr/bin/env python3
"""Cross-check abmseed-calibration's Sobol estimator against SciPy.

Feeds the model outputs computed in Rust (examples/sobol_scipy.rs) to
scipy.stats.sobol_indices, which then applies its own Saltelli (2010)
estimators, and requires both sets of indices to agree to 1e-10.
"""
import json
import sys

import numpy as np
from scipy.stats import sobol_indices

data = json.load(open(sys.argv[1]))
# SciPy wants f_A, f_B of shape (outputs, n) and f_AB of shape (d, outputs, n).
f_a = np.array(data["f_a"]).T
f_b = np.array(data["f_b"]).T
f_ab = np.array(data["f_ab"]).transpose(0, 2, 1)
n = f_a.shape[1]
result = sobol_indices(func={"f_A": f_a, "f_B": f_b, "f_AB": f_ab}, n=n)
names = ["x1", "x2", "x3"]
worst = 0.0
for idx in data["indices"]:
    d, o = names.index(idx["parameter"]), idx["output"]
    expected = (result.first_order[o, d], result.total_order[o, d])
    for got, want in zip((idx["first"], idx["total"]), expected):
        worst = max(worst, abs(got - want))
        if abs(got - want) > 1e-10:
            sys.exit(f"mismatch {idx['parameter']} output {o}: {got} vs SciPy {want}")
print(f"ok: {len(data['indices'])} indices agree with SciPy (max difference {worst:.1e})")
