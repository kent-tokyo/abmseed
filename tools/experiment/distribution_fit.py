"""Fit continuous statistical distributions to observed experiment data.

SciPy is an optional dependency. Fitted records are digest-wrapped JSON.
A digest detects changes, not authorship or scientific validity.
"""
import copy
import hashlib
import math
import numbers
import platform
from .digest import canonical, verify, wrap

FAMILIES = ('norm', 'expon', 'gamma', 'beta', 'lognorm', 'weibull_min',
            'weibull_max', 'rayleigh', 'logistic', 'laplace', 'cauchy', 't',
            'gumbel_r', 'gumbel_l', 'uniform', 'triang', 'pareto', 'invgauss',
            'fisk', 'genextreme')
MAX_OBSERVATIONS = 5000
MAX_EVALUATIONS = 5000
FIELDS = {'kind', 'version', 'family', 'parameters', 'fixed_location', 'fixed_scale',
          'observations', 'data_sha256', 'free_parameters', 'log_likelihood',
          'aic', 'bic', 'scipy_version', 'numpy_version', 'python_version', 'python_implementation'}


def _scipy():
    try:
        import numpy
        import scipy
        from scipy import optimize, stats
    except ImportError as exc:
        raise ImportError('Install scipy and numpy to use distribution fitting') from exc
    return numpy, scipy, optimize, stats


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f'{name} must be a finite number')
    try:
        result = float(value)
    except (OverflowError, ValueError):
        raise ValueError(f'{name} is outside the supported range') from None
    if not math.isfinite(result) or abs(result) > 1e100 or (type(value) is int and int(result) != value):
        raise ValueError(f'{name} must be finite, bounded and exactly representable')
    return result


def _values(values, minimum=1):
    if not isinstance(values, (list, tuple)) or not minimum <= len(values) <= MAX_OBSERVATIONS:
        raise ValueError(f'provide {minimum} to {MAX_OBSERVATIONS} observations')
    return [_number(v, 'observation') for v in values]


def _family(name):
    if type(name) is not str or name not in FAMILIES:
        raise ValueError('unsupported distribution family')
    return name


def _digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def _valid_parameters(distribution, params):
    if params[-1] <= 0:
        return False
    low, high = distribution.support(*params[:-2], loc=params[-2], scale=params[-1])
    return not math.isnan(low) and not math.isnan(high) and low < high


def fit(family, observations, *, fixed_location=None, fixed_scale=None):
    """Fit one of twenty families and return a digest-wrapped training record.

    Generic SciPy optimizer calls have a 5000-evaluation limit. Some SciPy
    distribution-specific implementations use their own fitting algorithm.
    """
    family = _family(family)
    data = _values(observations, minimum=3)
    if min(data) == max(data): raise ValueError('training data must vary')
    loc = None if fixed_location is None else _number(fixed_location, 'fixed_location')
    scale = None if fixed_scale is None else _number(fixed_scale, 'fixed_scale')
    if scale is not None and scale <= 0: raise ValueError('fixed_scale must be positive')
    numpy, scipy, optimize, stats = _scipy()
    distribution = getattr(stats, family)
    free = distribution.numargs + 2 - (loc is not None) - (scale is not None)
    if free <= 0: raise ValueError('at least one parameter must be estimated')

    def optimizer(fun, x0, args=(), disp=0):
        result = optimize.fmin(fun, x0, args=args, disp=False, full_output=True,
                               maxfun=MAX_EVALUATIONS, maxiter=MAX_EVALUATIONS)
        if result[4] != 0: raise ValueError('distribution fit did not converge within its budget')
        return result[0]

    kwargs = {'optimizer': optimizer}
    if loc is not None: kwargs['floc'] = loc
    if scale is not None: kwargs['fscale'] = scale
    try:
        parameters = [_number(v, 'fitted parameter') for v in distribution.fit(data, **kwargs)]
    except (ArithmeticError, RuntimeError) as exc:
        raise ValueError('distribution fit failed') from exc
    if len(parameters) != distribution.numargs + 2 or any(not math.isfinite(v) for v in parameters) or parameters[-1] <= 0:
        raise ValueError('fit produced invalid parameters')
    if not _valid_parameters(distribution, parameters):
        raise ValueError('fit produced invalid shape parameters')
    with numpy.errstate(all='ignore'):
        scores = distribution.logpdf(data, *parameters[:-2], loc=parameters[-2], scale=parameters[-1])
    if not numpy.all(numpy.isfinite(scores)):
        raise ValueError('fit does not assign finite density to every training observation')
    try:
        log_likelihood = _number(math.fsum(map(float, scores)), 'log likelihood')
        aic = _number(2*free-2*log_likelihood, 'AIC')
        bic = _number(math.log(len(data))*free-2*log_likelihood, 'BIC')
    except OverflowError:
        raise ValueError('fit summary is not finite') from None
    return wrap({'kind':'continuous-distribution-fit', 'version':1, 'family':family,
                 'parameters':parameters, 'fixed_location':loc, 'fixed_scale':scale,
                 'observations':len(data), 'data_sha256':_digest(data), 'free_parameters':free,
                 'log_likelihood':log_likelihood, 'aic':aic, 'bic':bic,
                 'scipy_version':scipy.__version__, 'numpy_version':numpy.__version__,
                 'python_version':platform.python_version(), 'python_implementation':platform.python_implementation()})


def inspect(record):
    """Verify the digest and the statistical record's shape and parameters."""
    payload = verify(record)
    if not isinstance(payload, dict) or set(payload) != FIELDS or payload['kind'] != 'continuous-distribution-fit' or type(payload['version']) is not int or payload['version'] != 1:
        raise ValueError('invalid fit record')
    family = _family(payload['family'])
    _, _, _, stats = _scipy()
    dist = getattr(stats, family)
    params = payload['parameters']
    if not isinstance(params, list) or len(params) != dist.numargs+2:
        raise ValueError('invalid fitted parameters')
    params = [_number(x, 'parameter') for x in params]
    if not _valid_parameters(dist, params):
        raise ValueError('invalid fitted parameters')
    loc, scale = payload['fixed_location'], payload['fixed_scale']
    if loc is not None and (_number(loc, 'fixed location') != params[-2]): raise ValueError('fixed location mismatch')
    if scale is not None and (_number(scale, 'fixed scale') != params[-1]): raise ValueError('fixed scale mismatch')
    n, k = payload['observations'], payload['free_parameters']
    if type(n) is not int or not 3 <= n <= MAX_OBSERVATIONS or type(k) is not int or k != len(params)-(loc is not None)-(scale is not None) or k <= 0:
        raise ValueError('invalid fit dimensions')
    digest = payload['data_sha256']
    if type(digest) is not str or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest): raise ValueError('invalid data digest')
    if any(type(payload[k]) is not str or not payload[k] for k in ('scipy_version', 'numpy_version', 'python_version', 'python_implementation')):
        raise ValueError('invalid runtime metadata')
    log_likelihood = _number(payload['log_likelihood'], 'log likelihood')
    aic, bic = _number(payload['aic'], 'AIC'), _number(payload['bic'], 'BIC')
    if not math.isclose(aic, 2*k-2*log_likelihood, rel_tol=1e-12, abs_tol=1e-12) or not math.isclose(bic, math.log(n)*k-2*log_likelihood, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError('inconsistent fit summary')
    return copy.deepcopy(payload)


def _evaluate(record, values, method):
    payload = inspect(record)
    data = _values(values)
    numpy, _, _, stats = _scipy()
    params = payload['parameters']
    with numpy.errstate(all='ignore'):
        result = getattr(getattr(stats, payload['family']), method)(data, *params[:-2], loc=params[-2], scale=params[-1])
    if not numpy.all(numpy.isfinite(result)):
        raise ValueError('distribution result is not finite')
    return [float(value) for value in result]


def cdf(record, observations):
    return _evaluate(record, observations, 'cdf')


def density(record, observations):
    return _evaluate(record, observations, 'pdf')


def quantiles(record, probabilities):
    probabilities = _values(probabilities)
    if any(not 0 < p < 1 for p in probabilities): raise ValueError('probabilities must be strictly between zero and one')
    return _evaluate(record, probabilities, 'ppf')


def holdout_log_likelihood(record, observations):
    """Evaluate distinct observations; caller controls whether they are holdout."""
    scores = _evaluate(record, observations, 'logpdf')
    try:
        total = math.fsum(scores)
    except OverflowError:
        raise ValueError('holdout log likelihood is not finite') from None
    if not math.isfinite(total): raise ValueError('holdout log likelihood is not finite')
    return {'count':len(scores), 'log_likelihood':total, 'mean_log_likelihood':total/len(scores)}


def rank(records, criterion='aic'):
    """Rank fits made on the same ordered data; ties retain input order."""
    if not isinstance(records, (list, tuple)) or not 1 <= len(records) <= 100:
        raise ValueError('provide between 1 and 100 records')
    if criterion not in ('aic', 'bic'): raise ValueError('criterion must be aic or bic')
    checked = [inspect(record) for record in records]
    if len({(item['data_sha256'], item['observations']) for item in checked}) != 1:
        raise ValueError('fits must use identical ordered training data')
    indices = sorted(range(len(checked)), key=lambda index: checked[index][criterion])
    return [{'index':index, 'family':checked[index]['family'], 'value':checked[index][criterion]} for index in indices]
