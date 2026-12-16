# Fitting continuous distributions to observations

This optional Python repository tool fits continuous distributions with SciPy. Install SciPy and NumPy separately. It was tested with SciPy 1.17.1 and NumPy 2.5.3. It is not part of the current published abmseed wheel.

```python
from tools.experiment import distribution_fit as models

observed = [0.8, 1.2, 1.5, 2.1, 2.4]
normal = models.fit('norm', observed)
logistic = models.fit('logistic', observed)
print(models.rank([normal, logistic], criterion='aic'))
print(models.quantiles(normal, [0.1, 0.5, 0.9]))
print(models.holdout_log_likelihood(normal, [1.0, 1.7]))
```

The 20 SciPy distribution families available for fitting are `norm`, `expon`, `gamma`, `beta`, `lognorm`, `weibull_min`, `weibull_max`, `rayleigh`, `logistic`, `laplace`, `cauchy`, `t`, `gumbel_r`, `gumbel_l`, `uniform`, `triang`, `pareto`, `invgauss`, `fisk` and `genextreme`. This adapter calls SciPy's maximum-likelihood fits. It does not independently implement the underlying estimators.

`fit` requires 3–5,000 finite, varying observations. Optional `fixed_location` and `fixed_scale` use SciPy's `floc` and `fscale` conventions; the scale must be positive and at least one parameter must remain free. Some distributions have restricted support, so fixed parameters may make the observations invalid. Generic SciPy optimizer calls are limited to 5,000 function evaluations; distribution-specific SciPy fitting methods can use their own algorithms and are not covered by that limit. A successful fit does not guarantee a global optimum or an adequate model.

Records contain fitted parameters, the number of estimated parameters, training log likelihood, AIC, BIC, the ordered training data's SHA-256 digest, and runtime versions. They do not contain the observations themselves. The record envelope detects accidental changes but is not a signature. Because the data are not embedded, its declared data digest cannot be independently checked without the original data. Preserve the original observations and model configuration separately. `rank` only compares records with the same declared ordered data digest and sample count; ties retain their input order. AIC and BIC are in-sample criteria, not evidence of out-of-sample validity.

`cdf`, `density`, and `quantiles` evaluate a fitted model. Quantile probabilities must be strictly between zero and one; non-finite results raise `ValueError`. `holdout_log_likelihood` scores a supplied sample but does not check whether it is truly independent. Use independent observations and, for simulation-generated data, independent seeds to evaluate generalization. Numerical behavior and fitted parameters can change with SciPy, NumPy or Python versions.

Run `python -m unittest discover -s tests/experiment -p test_distribution_fit.py`. Numerical tests skip when SciPy is unavailable, and input validation tests run without it.
