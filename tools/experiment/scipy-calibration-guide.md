# SciPy calibration for custom models

This optional repository tool minimizes a scalar loss supplied by the researcher. Install SciPy 1.14 or later separately. It was tested with SciPy 1.17.1. The tool is not part of the current published abmseed wheel.

```python
from tools.experiment.scipy_calibration import calibrate

def loss(parameters):
    density, threshold = parameters
    return (density - 0.6)**2 + (threshold - 0.3)**2

result = calibrate(loss, [0.4, 0.5], method='differential-evolution',
                   bounds=[(0, 1), (0, 1)], seed=17, max_evaluations=500)
print(result['best'])
```

The 20 available algorithms are SciPy's 15 local methods `Nelder-Mead`, `Powell`, `CG`, `BFGS`, `Newton-CG`, `L-BFGS-B`, `TNC`, `COBYLA`, `COBYQA`, `SLSQP`, `trust-constr`, `dogleg`, `trust-ncg`, `trust-krylov`, and `trust-exact`, plus five global algorithms `differential-evolution`, `dual-annealing`, `shgo`, `direct`, and `basin-hopping`. SHGO is offered with two distinct sampling settings, `shgo-simplicial` and `shgo-sobol`, for 21 method names. These are calls to SciPy implementations, not independently implemented optimizers.

`Newton-CG`, `dogleg`, `trust-ncg`, `trust-krylov`, and `trust-exact` require an analytic `jac` callback. The last four also require an analytic `hess` callback. These callbacks receive the NumPy arrays supplied by SciPy. Other gradient-capable local methods accept an optional `jac`. Derivative-free and global methods reject derivative callbacks in this API.

Finite bounds are required for differential evolution, dual annealing, both SHGO settings and DIRECT. Bounds are also supported for Nelder-Mead, Powell, L-BFGS-B, TNC, COBYLA, COBYQA, SLSQP and trust-constr. Other local methods and basin hopping reject bounds here. The initial point must be in bounds even for SHGO and DIRECT, which do not use it. Some solvers may evaluate outside a supplied bound during their search. The callback must handle such points safely. These evaluations are marked `within_bounds: false` and cannot become the reported best candidate.

The `max_evaluations` limit counts objective calls, including duplicate and out-of-bound points. It does not count or limit gradient or Hessian callbacks, nor does it bound the time taken by an individual simulation or all of SciPy's internal work. A budget stop is returned with `success: false` and the best feasible sampled point. A solver can also stop without convergence for other reasons. Always inspect `success`, `message`, the history and independent validation results. The best point is chosen from all feasible objective evaluations, which need not be the final point reported by SciPy.

Randomized methods require an explicit 32-bit seed. The result contains the method, initial point, bounds, seed, evaluation limit, loss history, SciPy and NumPy versions, and Python implementation and version. The caller must separately record the model code, data, parameter meaning and simulation seeds. A seeded optimizer does not make a stochastic objective reproducible. Avoid using the same observations both to fit and to claim model validity; evaluate the selected candidate on independent data and seeds.

Inputs are finite numeric lists or tuples with 1–16 parameters. Bounds are finite strictly increasing pairs. Losses must be finite real numbers. Objective exceptions and invalid results stop the operation; they are not converted to successful fits. SciPy optimizers have different mathematical assumptions and may not find a global optimum, particularly for noisy, discontinuous or multimodal simulations.

Run `python -m unittest discover -s tests/experiment -p test_scipy_calibration.py` with SciPy installed. Configuration tests run without it; solver tests skip if it is unavailable.
