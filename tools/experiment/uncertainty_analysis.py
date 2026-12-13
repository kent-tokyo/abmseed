"""Bounded bootstrap intervals, randomization tests and p-value adjustments."""
from bisect import bisect_left, bisect_right
import json
import math
import platform
import random
import statistics
import sys

from . import paired_metric_series as paired
from .digest import load_json

MAX_ROWS = 100_000
MAX_DRAWS = 2_000_000
MAX_VALUE = 1e100


def _sample(values, binary=False):
    if type(values) is not list or not 2 <= len(values) <= MAX_ROWS:
        raise ValueError('samples must contain at least two and at most 100000 values')
    result = []
    for value in values:
        if binary and (type(value) is not int or value not in (0, 1)):
            raise ValueError('binary values must be integers 0 or 1')
        v = paired._numeric(value)
        if v is None or abs(v) > MAX_VALUE:
            raise ValueError('values must be finite and within the supported range')
        result.append(v)
    return result


def _prob(value, name, inclusive=False):
    value = paired._numeric(value)
    if value is None or not (0 <= value <= 1 if inclusive else 0 < value < 1):
        raise ValueError(f'invalid {name}')
    return value


def _settings(seed, resamples, confidence, width):
    seed = paired._u64(seed)
    if type(resamples) is not int or not 1 <= resamples <= 100_000 or resamples * width > MAX_DRAWS:
        raise ValueError('resamples exceed work limit')
    return seed, _prob(confidence, 'confidence')


def _finite(value):
    if value is None or not math.isfinite(value):
        raise ValueError('statistic is undefined or not representable in an observed or resampled dataset')
    return value


def _nearest(values, probability):
    return values[min(len(values)-1, max(0, math.ceil(probability * len(values))-1))]


def _bootstrap(samples, statistic, seed, resamples, confidence, pairing=False, method='percentile'):
    width = sum(map(len, samples))
    seed, confidence = _settings(seed, resamples, confidence, width)
    if method not in ('percentile', 'basic'):
        raise ValueError('method must be percentile or basic')
    if pairing and any(len(s) != len(samples[0]) for s in samples):
        raise ValueError('paired samples must have matching lengths')
    estimate = _finite(statistic(*samples))
    rng = random.Random(int(seed))
    estimates = []
    for _ in range(resamples):
        if pairing:
            indices = [rng.randrange(len(samples[0])) for _ in samples[0]]
            draws = [[row[i] for i in indices] for row in samples]
        else:
            draws = [[row[rng.randrange(len(row))] for _ in row] for row in samples]
        estimates.append(_finite(statistic(*draws)))
    estimates.sort()
    tail = (1-confidence)/2
    lower, upper = _nearest(estimates, tail), _nearest(estimates, 1-tail)
    if method == 'basic':
        lower, upper = _finite(estimate+(estimate-upper)), _finite(estimate+(estimate-lower))
    return {'estimate':estimate, 'lower':lower, 'upper':upper, 'confidence':confidence,
            'resamples':resamples, 'seed':seed, 'method':method, 'quantile':'nearest-rank',
            'rng':'python-random-v1', 'python_implementation':platform.python_implementation(),
            'python_version':platform.python_version(), 'sample_sizes':[len(s) for s in samples]}


def _single(values, statistic, seed, resamples, confidence, method):
    return _bootstrap([_sample(values)], statistic, seed, resamples, confidence, method=method)


def mean_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _single(values, statistics.fmean, seed, resamples, confidence, method)


def median_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _single(values, statistics.median, seed, resamples, confidence, method)


def quantile_interval(values, probability, seed=0, resamples=1000, confidence=.95, method='percentile'):
    probability = _prob(probability, 'probability', inclusive=True)
    def quantile(sample):
        ordered = sorted(sample)
        pos = (len(ordered)-1)*probability
        lo, hi = math.floor(pos), math.ceil(pos)
        return ordered[lo] + (ordered[hi]-ordered[lo])*(pos-lo)
    result = _single(values, quantile, seed, resamples, confidence, method)
    result['probability'] = probability
    return result


def trimmed_mean_interval(values, trim=0.1, seed=0, resamples=1000, confidence=.95, method='percentile'):
    trim = _prob(trim, 'trim', inclusive=True)
    if trim >= .5:
        raise ValueError('trim must be less than 0.5')
    def trimmed(sample):
        k = math.floor(len(sample)*trim)
        ordered = sorted(sample)
        return statistics.fmean(ordered[k:len(ordered)-k])
    result = _single(values, trimmed, seed, resamples, confidence, method)
    result['trim'] = trim
    return result


def variance_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _single(values, statistics.variance, seed, resamples, confidence, method)


def stddev_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _single(values, statistics.stdev, seed, resamples, confidence, method)


def mad_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def mad(sample):
        center = statistics.median(sample)
        return statistics.median(abs(x-center) for x in sample)
    return _single(values, mad, seed, resamples, confidence, method)


def gini_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    data = _sample(values)
    if any(v < 0 for v in data):
        raise ValueError('Gini requires nonnegative values')
    def gini(sample):
        ordered = sorted(sample)
        scale = max(ordered)
        if scale == 0:
            return None
        normalized = [v/scale for v in ordered]
        n = len(ordered)
        return math.fsum((2*i-n-1)*v for i, v in enumerate(normalized, 1))/(n*math.fsum(normalized))
    return _bootstrap([data], gini, seed, resamples, confidence, method=method)


def _paired(left, right, statistic, seed, resamples, confidence, method, binary=False):
    return _bootstrap([_sample(left,binary), _sample(right,binary)], statistic, seed, resamples,
                      confidence, pairing=True, method=method)


def paired_mean_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _paired(left,right,lambda a,b: statistics.fmean(y-x for x,y in zip(a,b)),seed,resamples,confidence,method)


def paired_median_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _paired(left,right,lambda a,b: statistics.median(y-x for x,y in zip(a,b)),seed,resamples,confidence,method)


def paired_effect_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def effect(a,b):
        differences = [y-x for x,y in zip(a,b)]
        sd = statistics.stdev(differences)
        return statistics.fmean(differences)/sd if sd else None
    return _paired(left,right,effect,seed,resamples,confidence,method)


def _independent(left, right, statistic, seed, resamples, confidence, method, binary=False):
    return _bootstrap([_sample(left,binary), _sample(right,binary)], statistic, seed, resamples, confidence, method=method)


def independent_mean_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _independent(left,right,lambda a,b: statistics.fmean(v-a[0] for v in b)-statistics.fmean(v-a[0] for v in a),seed,resamples,confidence,method)


def independent_median_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _independent(left,right,lambda a,b: statistics.median([v-a[0] for v in b])-statistics.median([v-a[0] for v in a]),seed,resamples,confidence,method)


def independent_mean_ratio_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def ratio(a,b):
        denominator = statistics.fmean(a)
        return statistics.fmean(b)/denominator if denominator else None
    return _independent(left,right,ratio,seed,resamples,confidence,method)


def proportion_interval(values, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _bootstrap([_sample(values,True)], statistics.fmean, seed,resamples,confidence,method=method)


def paired_proportion_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _paired(left,right,lambda a,b: statistics.fmean(y-x for x,y in zip(a,b)),seed,resamples,confidence,method,binary=True)


def risk_difference_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    return _independent(left,right,lambda a,b: statistics.fmean(b)-statistics.fmean(a),seed,resamples,confidence,method,binary=True)


def risk_ratio_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def ratio(a,b):
        pa,pb = statistics.fmean(a),statistics.fmean(b)
        return pb/pa if pa else None
    return _independent(left,right,ratio,seed,resamples,confidence,method,binary=True)


def odds_ratio_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def ratio(a,b):
        pa,pb = statistics.fmean(a),statistics.fmean(b)
        return (pb/(1-pb))/(pa/(1-pa)) if 0 < pa < 1 and 0 < pb < 1 else None
    return _independent(left,right,ratio,seed,resamples,confidence,method,binary=True)


def pearson_interval(left, right, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def correlation(a,b):
        if min(a) == max(a) or min(b) == max(b):
            return None
        amin,amax,bmin,bmax = min(a),max(a),min(b),max(b)
        x = [(v-amin)/(amax-amin) for v in a]
        y = [(v-bmin)/(bmax-bmin) for v in b]
        return max(-1.0,min(1.0,statistics.correlation(x,y)))
    return _paired(left,right,correlation,seed,resamples,confidence,method)


def auc_interval(negative, positive, seed=0, resamples=1000, confidence=.95, method='percentile'):
    def auc(a,b):
        ordered = sorted(a)
        return math.fsum((bisect_left(ordered,v)+bisect_right(ordered,v))/(2*len(a)) for v in b)/len(b)
    return _independent(negative,positive,auc,seed,resamples,confidence,method)


def _permutation(left, right, seed, resamples, pairing):
    a,b = _sample(left),_sample(right)
    seed,_ = _settings(seed,resamples,.95,len(a)+len(b))
    if pairing and len(a) != len(b):
        raise ValueError('paired samples must have matching lengths')
    anchor = a[0]
    estimate = (statistics.fmean(y-x for x,y in zip(a,b)) if pairing else
                statistics.fmean(v-anchor for v in b)-statistics.fmean(v-anchor for v in a))
    rng = random.Random(int(seed))
    extreme = 0
    if pairing:
        differences = [y-x for x,y in zip(a,b)]
        for _ in range(resamples):
            candidate = statistics.fmean(v if rng.randrange(2) else -v for v in differences)
            extreme += abs(candidate) >= abs(estimate)
    else:
        combined = a+b
        for _ in range(resamples):
            rng.shuffle(combined)
            candidate = (statistics.fmean(v-anchor for v in combined[len(a):])-
                         statistics.fmean(v-anchor for v in combined[:len(a)]))
            extreme += abs(candidate) >= abs(estimate)
    return {'estimate':estimate, 'p_value':(extreme+1)/(resamples+1), 'extreme':extreme,
            'resamples':resamples, 'seed':seed, 'alternative':'two-sided', 'rng':'python-random-v1',
            'python_implementation':platform.python_implementation(), 'python_version':platform.python_version(),
            'sample_sizes':[len(a),len(b)]}


def paired_permutation_test(left, right, seed=0, resamples=1000):
    return _permutation(left,right,seed,resamples,True)


def independent_permutation_test(left, right, seed=0, resamples=1000):
    return _permutation(left,right,seed,resamples,False)


def _pvalues(values):
    if type(values) is not list or len(values) > MAX_ROWS:
        raise ValueError('p values must be an array')
    return [_prob(v,'p value',inclusive=True) for v in values]


def benjamini_hochberg(values):
    p = _pvalues(values)
    order = sorted(range(len(p)), key=lambda i:p[i])
    result = [0.0]*len(p)
    previous = 1.0
    for rank in range(len(order),0,-1):
        i = order[rank-1]
        previous = min(previous,p[i]*len(p)/rank)
        result[i] = previous
    return result


def holm(values):
    p = _pvalues(values)
    order = sorted(range(len(p)), key=lambda i:p[i])
    result = [0.0]*len(p)
    previous = 0.0
    for rank,i in enumerate(order):
        previous = max(previous, min(1.0,p[i]*(len(p)-rank)))
        result[i] = previous
    return result


def bonferroni(values):
    p = _pvalues(values)
    return [min(1.0, v*len(p)) for v in p]


def wilson_interval(successes, trials, confidence=.95):
    if type(trials) is not int or not 1 <= trials <= 2**53 or type(successes) is not int or not 0 <= successes <= trials:
        raise ValueError('invalid binomial counts')
    confidence = _prob(confidence, 'confidence')
    upper_tail = (1-confidence)/2
    try:
        z = -statistics.NormalDist().inv_cdf(upper_tail)
    except statistics.StatisticsError:
        raise ValueError('confidence is not representable') from None
    proportion = successes/trials
    denominator = 1+z*z/trials
    center = (proportion+z*z/(2*trials))/denominator
    radius = z*math.sqrt(proportion*(1-proportion)/trials+z*z/(4*trials*trials))/denominator
    return {'estimate':proportion, 'lower':0.0 if successes == 0 else max(0.0,center-radius),
            'upper':1.0 if successes == trials else min(1.0,center+radius),
            'successes':successes, 'trials':trials, 'confidence':confidence, 'method':'wilson'}


_NAMES = ('mean_interval','median_interval','quantile_interval','trimmed_mean_interval','variance_interval',
          'stddev_interval','mad_interval','gini_interval','paired_mean_interval','paired_median_interval',
          'paired_effect_interval','independent_mean_interval','independent_median_interval',
          'independent_mean_ratio_interval','proportion_interval','paired_proportion_interval',
          'risk_difference_interval','risk_ratio_interval','odds_ratio_interval','pearson_interval','auc_interval',
          'paired_permutation_test','independent_permutation_test','benjamini_hochberg','holm','bonferroni','wilson_interval')
_OPERATIONS = {name.replace('_','-'):globals()[name] for name in _NAMES}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in _OPERATIONS:
        raise SystemExit('usage: python -m tools.experiment.uncertainty_analysis OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    json.dump(_OPERATIONS[sys.argv[1]](**request), sys.stdout, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
