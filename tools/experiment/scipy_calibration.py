"""Bounded-evaluation SciPy optimization for user-supplied model objectives.

An objective is trusted local Python code. It receives a tuple of floats and
returns one finite real loss to minimize. The objective is responsible for
seeding any stochastic simulation it runs.
"""
import math
import numbers
import platform

LOCAL = ('Nelder-Mead', 'Powell', 'CG', 'BFGS', 'Newton-CG', 'L-BFGS-B',
         'TNC', 'COBYLA', 'COBYQA', 'SLSQP', 'trust-constr', 'dogleg',
         'trust-ncg', 'trust-krylov', 'trust-exact')
GLOBAL = ('differential-evolution', 'dual-annealing', 'shgo-simplicial',
          'shgo-sobol', 'direct', 'basin-hopping')
METHODS = LOCAL + GLOBAL
BOUNDED_LOCAL = {'Nelder-Mead', 'Powell', 'L-BFGS-B', 'TNC', 'COBYLA',
                 'COBYQA', 'SLSQP', 'trust-constr'}
GRADIENT = {'CG', 'BFGS', 'Newton-CG', 'L-BFGS-B', 'TNC', 'SLSQP',
            'trust-constr', 'dogleg', 'trust-ncg', 'trust-krylov', 'trust-exact'}
REQUIRE_GRADIENT = {'Newton-CG', 'dogleg', 'trust-ncg', 'trust-krylov', 'trust-exact'}
HESSIAN = {'Newton-CG', 'trust-constr', 'dogleg', 'trust-ncg', 'trust-krylov', 'trust-exact'}
REQUIRE_HESSIAN = {'dogleg', 'trust-ncg', 'trust-krylov', 'trust-exact'}
RANDOMIZED = {'differential-evolution', 'dual-annealing', 'basin-hopping'}


class _BudgetReached(Exception):
    pass


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f'{name} must be a finite real number')
    try:
        result = float(value)
    except (OverflowError, ValueError):
        raise ValueError(f'{name} is not representable') from None
    if not math.isfinite(result) or abs(result) > 1e100 or (type(value) is int and int(result) != value):
        raise ValueError(f'{name} must be finite, bounded and representable')
    return result


def _vector(values, name):
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 16:
        raise ValueError(f'{name} must contain between 1 and 16 values')
    return tuple(_number(value, name) for value in values)


def calibrate(objective, x0, *, method, bounds=None, jac=None, hess=None,
              max_evaluations=1000, seed=None):
    """Minimize objective and return best sampled point and complete loss history.

    Objective evaluations are capped. Analytic derivative calls are not counted.
    The returned best point is the best actual evaluation, not necessarily the
    final optimizer point. No automatic gradient or stochastic-model seed is
    imposed; callers must supply deterministic objectives when replay is needed.
    """
    if not callable(objective): raise ValueError('objective must be callable')
    x0 = _vector(x0, 'initial point')
    if type(method) is not str or method not in METHODS: raise ValueError('unknown method')
    if type(max_evaluations) is not int or not 1 <= max_evaluations <= 10000:
        raise ValueError('max_evaluations must be between 1 and 10000')
    if seed is not None and (type(seed) is not int or not 0 <= seed < 2**32):
        raise ValueError('seed must be an unsigned 32-bit integer')
    if method in RANDOMIZED and seed is None: raise ValueError('randomized methods require an explicit seed')
    if jac is not None and (not callable(jac) or method not in GRADIENT):
        raise ValueError('method does not accept the provided gradient')
    if hess is not None and (not callable(hess) or method not in HESSIAN):
        raise ValueError('method does not accept the provided Hessian')
    if method in REQUIRE_GRADIENT and jac is None: raise ValueError('method requires an analytic gradient')
    if method in REQUIRE_HESSIAN and hess is None: raise ValueError('method requires an analytic Hessian')
    if bounds is not None:
        if not isinstance(bounds, (list, tuple)) or len(bounds) != len(x0):
            raise ValueError('bounds must contain one pair per parameter')
        parsed = []
        for i, pair in enumerate(bounds):
            if not isinstance(pair, (list, tuple)) or len(pair) != 2: raise ValueError('invalid bounds')
            low, high = (_number(value, 'bound') for value in pair)
            if low >= high or not low <= x0[i] <= high: raise ValueError('invalid bounds or initial point')
            parsed.append((low, high))
        bounds = tuple(parsed)
        if method in LOCAL and method not in BOUNDED_LOCAL or method == 'basin-hopping':
            raise ValueError('method does not enforce bounds')
    elif method in GLOBAL and method != 'basin-hopping':
        raise ValueError('global method requires finite bounds')
    try:
        import scipy
        import numpy
        from scipy import optimize
    except ImportError as exc:
        raise ImportError('Install scipy to run calibration') from exc

    history = []
    best = None
    def evaluate(raw):
        nonlocal best
        if len(history) >= max_evaluations: raise _BudgetReached
        point = tuple(_number(value, 'candidate') for value in raw)
        value = _number(objective(point), 'objective result')
        feasible = bounds is None or all(low <= v <= high for v, (low, high) in zip(point, bounds))
        entry = {'parameters': list(point), 'loss': value, 'within_bounds': feasible}
        history.append(entry)
        if feasible and (best is None or value < best['loss']):
            best = {'parameters': list(point), 'loss': value}
        return value

    try:
        if method in LOCAL:
            options = {'maxfun': max_evaluations} if method == 'TNC' else {'maxiter': max_evaluations}
            result = optimize.minimize(evaluate, x0, method=method, bounds=bounds, jac=jac, hess=hess, options=options)
        elif method == 'differential-evolution':
            result = optimize.differential_evolution(evaluate, bounds, seed=seed, x0=x0, workers=1)
        elif method == 'dual-annealing':
            result = optimize.dual_annealing(evaluate, bounds, seed=seed, x0=x0, maxfun=max_evaluations)
        elif method == 'direct':
            result = optimize.direct(evaluate, bounds, maxfun=max_evaluations)
        elif method in ('shgo-simplicial', 'shgo-sobol'):
            result = optimize.shgo(evaluate, bounds, n=32, iters=1, sampling_method=method.removeprefix('shgo-'), workers=1)
        else:
            result = optimize.basinhopping(evaluate, x0, seed=seed, niter=100)
        success, message = bool(result.success), str(result.message)
    except _BudgetReached:
        success, message = False, 'objective evaluation budget exhausted'
    if best is None: raise ValueError('optimizer produced no feasible objective evaluations')
    return {'method': method, 'seed': seed, 'initial_point': list(x0),
            'bounds': [list(pair) for pair in bounds] if bounds is not None else None,
            'max_evaluations': max_evaluations, 'best': best, 'history': history,
            'success': success, 'message': message, 'scipy_version': scipy.__version__, 'numpy_version': numpy.__version__,
            'python_implementation': platform.python_implementation(), 'python_version': platform.python_version()}
