"""Seeded distributions for constructing heterogeneous agent populations.

Sampling uses Python's random.Random and returns a list. Reproduce results
with the same Python implementation, version, parameters, and seed.
"""
import math
import random

MAX_SAMPLES = 100_000
MAX_WORK = 5_000_000
MAX_PARAMETER = 1e100

# Each entry lists the exact accepted parameter names.
PARAMETERS = {
    'uniform': ('low', 'high'), 'discrete_uniform': ('low', 'high'),
    'bernoulli': ('p',), 'binomial': ('trials', 'p'), 'geometric': ('p',),
    'poisson': ('rate',), 'exponential': ('rate',), 'gamma': ('shape', 'scale'),
    'beta': ('alpha', 'beta'), 'normal': ('mean', 'stddev'),
    'lognormal': ('mean', 'stddev'), 'triangular': ('low', 'mode', 'high'),
    'weibull': ('shape', 'scale'), 'pareto': ('shape', 'scale'),
    'von_mises': ('mu', 'kappa'), 'logistic': ('location', 'scale'),
    'laplace': ('location', 'scale'), 'cauchy': ('location', 'scale'),
    'gumbel': ('location', 'scale'), 'rayleigh': ('scale',),
}


def _number(value, name):
    if type(value) not in (int, float):
        raise ValueError(f'{name} must be a finite number')
    try:
        v = float(value)
    except OverflowError:
        raise ValueError(f'{name} is outside the supported range') from None
    if not math.isfinite(v) or abs(v) > MAX_PARAMETER:
        raise ValueError(f'{name} is outside the supported range')
    return v


def _open_uniform(rng):
    while True:
        u = rng.random()
        if u > 0:
            return u


def sample(distribution, count, seed, **parameters):
    """Draw a reproducible sample using a fresh RNG and explicit parameters.

    Geometric counts trials up to and including the first success. Poisson
    uses exponential arrivals with rate bounded to 100.
    """
    if type(distribution) is not str or distribution not in PARAMETERS:
        raise ValueError('unknown distribution')
    if type(count) is not int or not 0 <= count <= MAX_SAMPLES:
        raise ValueError('sample count must be between 0 and 100000')
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('seed must be an unsigned 64-bit integer')
    if set(parameters) != set(PARAMETERS[distribution]):
        raise ValueError('incorrect distribution parameters')
    p = {name: _number(value, name) for name, value in parameters.items()}
    if distribution in ('uniform', 'triangular') and p['low'] >= p['high']:
        raise ValueError('low must be less than high')
    if distribution == 'discrete_uniform' and p['low'] > p['high']:
        raise ValueError('low must not exceed high')
    if distribution == 'triangular' and not p['low'] <= p['mode'] <= p['high']:
        raise ValueError('mode must lie within bounds')
    if distribution == 'discrete_uniform':
        if any(type(parameters[n]) is not int or abs(parameters[n]) > 2**53 for n in ('low', 'high')):
            raise ValueError('integer endpoints must fit within 2^53')
    if 'p' in p and not (0 <= p['p'] <= 1 and (distribution != 'geometric' or p['p'] > 0)):
        raise ValueError('invalid probability')
    if distribution == 'poisson' and p['rate'] < 0:
        raise ValueError('poisson rate must be nonnegative')
    for key in ('shape', 'scale', 'alpha', 'beta', 'rate'):
        if key in p and p[key] <= 0 and not (key == 'rate' and distribution == 'poisson' and p[key] == 0):
            raise ValueError(f'{key} must be positive')
    if 'stddev' in p and p['stddev'] < 0:
        raise ValueError('stddev must be nonnegative')
    if 'kappa' in p and not 0 <= p['kappa'] <= 1e6:
        raise ValueError('kappa must be between 0 and 1000000')
    if distribution == 'poisson' and (p['rate'] > 100 or count * (p['rate'] + 1) > MAX_WORK):
        raise ValueError('poisson exceeds work limit')
    if distribution == 'binomial':
        trials = parameters['trials']
        if type(trials) is not int or not 0 <= trials <= MAX_WORK or count * trials > MAX_WORK:
            raise ValueError('binomial exceeds work limit')
    rng = random.Random(seed)

    def one():
        if distribution == 'uniform': return rng.uniform(p['low'], p['high'])
        if distribution == 'discrete_uniform': return rng.randint(parameters['low'], parameters['high'])
        if distribution == 'bernoulli': return int(rng.random() < p['p'])
        if distribution == 'binomial': return sum(rng.random() < p['p'] for _ in range(trials))
        if distribution == 'geometric':
            return 1 if p['p'] == 1 else math.floor(math.log(_open_uniform(rng)) / math.log1p(-p['p'])) + 1
        if distribution == 'poisson':
            elapsed, k = 0.0, 0
            while True:
                elapsed -= math.log(_open_uniform(rng))
                if elapsed > p['rate']:
                    return k
                k += 1
        if distribution == 'exponential': return rng.expovariate(p['rate'])
        if distribution == 'gamma': return rng.gammavariate(p['shape'], p['scale'])
        if distribution == 'beta': return rng.betavariate(p['alpha'], p['beta'])
        if distribution == 'normal': return rng.gauss(p['mean'], p['stddev'])
        if distribution == 'lognormal': return rng.lognormvariate(p['mean'], p['stddev'])
        if distribution == 'triangular': return rng.triangular(p['low'], p['high'], p['mode'])
        if distribution == 'weibull': return rng.weibullvariate(p['scale'], p['shape'])
        if distribution == 'pareto': return p['scale'] * rng.paretovariate(p['shape'])
        if distribution == 'von_mises': return rng.vonmisesvariate(p['mu'], p['kappa'])
        if distribution == 'rayleigh': return p['scale'] * math.sqrt(-2 * math.log(_open_uniform(rng)))
        u = _open_uniform(rng)
        if distribution == 'logistic': return p['location'] + p['scale'] * (math.log(u) - math.log1p(-u))
        if distribution == 'laplace': return p['location'] + p['scale'] * (math.log(2*u) if u < .5 else -math.log(2*(1-u)))
        if distribution == 'cauchy': return p['location'] + p['scale'] * math.tan(math.pi * (u - .5))
        return p['location'] - p['scale'] * math.log(-math.log(u))

    try:
        result = [one() for _ in range(count)]
    except (OverflowError, ZeroDivisionError, ValueError):
        raise ValueError('sample cannot be represented for these parameters') from None
    if any(not math.isfinite(value) for value in result):
        raise ValueError('sample cannot be represented for these parameters')
    return result
