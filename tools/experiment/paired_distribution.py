"""Distribution and convergence diagnostics for paired holdout differences.

This summarizes selected simulation seeds, not measurement uncertainty or
selection bias. Bootstrap intervals assume exchangeable independent pairs.
"""
import csv
import json
import math
import platform
import random
import statistics
import sys

from .digest import load_json
from .holdout_diagnostics import paired_rows
from .validation import finite_number


def _integer(value, lo, hi, name):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{name} must be an integer between {lo} and {hi}')
    return value


def _config(bins, seed, resamples, confidence):
    _integer(bins, 1, 1000, 'bins')
    _integer(seed, 0, 2**64 - 1, 'bootstrap seed')
    _integer(resamples, 1, 100_000, 'resamples')
    if not finite_number(confidence) or not 0 < confidence < 1:
        raise ValueError('confidence must be strictly between 0 and 1')


def _quantile(values, probability):
    position = (len(values) - 1) * probability
    lower, upper = math.floor(position), math.ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def _nearest(values, probability):
    return values[max(0, min(len(values) - 1, math.ceil(probability * len(values)) - 1))]


def _moments(values):
    n = len(values)
    if not n:
        return {k: None for k in ('mean', 'median', 'minimum', 'maximum', 'q05', 'q25', 'q75', 'q95',
                                  'iqr', 'population_stddev', 'sample_stddev', 'standard_error',
                                  'median_absolute_deviation', 'mean_absolute_deviation',
                                  'coefficient_of_variation', 'skewness', 'excess_kurtosis',
                                  'mean_absolute_difference', 'root_mean_square_difference')}
    ordered = sorted(values)
    mean = statistics.fmean(values)
    median = statistics.median(values)
    centered = [v - mean for v in values]
    sd = statistics.pstdev(values)
    cv = sd / abs(mean) if mean else None
    if cv is not None and not math.isfinite(cv):
        cv = None
    sample_sd = statistics.stdev(values) if n > 1 else None
    return {'mean': mean, 'median': median, 'minimum': ordered[0], 'maximum': ordered[-1],
            'q05': _quantile(ordered, .05), 'q25': _quantile(ordered, .25),
            'q75': _quantile(ordered, .75), 'q95': _quantile(ordered, .95),
            'iqr': _quantile(ordered, .75) - _quantile(ordered, .25),
            'population_stddev': sd, 'sample_stddev': sample_sd,
            'standard_error': sample_sd / math.sqrt(n) if sample_sd is not None else None,
            'median_absolute_deviation': statistics.median(abs(v - median) for v in values),
            'mean_absolute_deviation': statistics.fmean(abs(v) for v in centered),
            'coefficient_of_variation': cv,
            'skewness': statistics.fmean((v / sd)**3 for v in centered) if sd else None,
            'excess_kurtosis': statistics.fmean((v / sd)**4 for v in centered) - 3 if sd else None,
            'mean_absolute_difference': statistics.fmean(abs(v) for v in values),
            'root_mean_square_difference': math.sqrt(statistics.fmean(v*v for v in values))}


def _serial(rows):
    # Missing values break adjacency rather than joining distant observations.
    pairs = [(a['difference'], b['difference']) for a, b in zip(rows, rows[1:])
             if a['difference'] is not None and b['difference'] is not None]
    correlation = None
    if len(pairs) >= 2:
        x, y = zip(*pairs)
        if min(x) != max(x) and min(y) != max(y):
            # Normalize before correlation to avoid underflow for tiny differences.
            xs = [(v - min(x)) / (max(x) - min(x)) for v in x]
            ys = [(v - min(y)) / (max(y) - min(y)) for v in y]
            correlation = max(-1.0, min(1.0, statistics.correlation(xs, ys)))
    return {'adjacent_valid_pairs': len(pairs), 'lag1_correlation': correlation}


def _histogram(values, bins):
    # Shared fixed edges permit comparison across sessions and include both endpoints.
    counts = [0] * bins
    for value in values:
        index = min(bins - 1, int((value + 1) * bins / 2))
        counts[index] += 1
    return [{'lower': -1 + 2 * i / bins, 'upper': -1 + 2 * (i + 1) / bins,
             'upper_inclusive': i == bins - 1, 'count': count,
             'fraction': count / len(values) if values else None} for i, count in enumerate(counts)]


def _ecdf(values):
    ordered = sorted(values)
    result = []
    for i, value in enumerate(ordered):
        if i + 1 == len(ordered) or ordered[i + 1] != value:
            result.append({'value': value, 'count_at_or_below': i + 1, 'fraction': (i + 1) / len(ordered)})
    return result


def _running(rows):
    # Neumaier compensated sum retains accuracy without quadratic rescanning.
    count = 0
    total = correction = 0.0
    result = []
    for row in rows:
        value = row['difference']
        if value is not None:
            updated = total + value
            correction += (total - updated) + value if abs(total) >= abs(value) else (value - updated) + total
            total = updated
            count += 1
        result.append({'seed': row['seed'], 'difference': value, 'valid_so_far': count,
                       'mean_so_far': (total + correction) / count if count else None})
    return result


def _bootstrap(values, seed, resamples, confidence):
    if not values:
        return {'lower': None, 'upper': None}
    if len(values) * resamples > 10_000_000:
        raise ValueError('bootstrap exceeds 10000000 sampled values')
    rng = random.Random(seed)
    estimates = sorted(statistics.fmean(rng.choice(values) for _ in values) for _ in range(resamples))
    tail = (1 - confidence) / 2
    return {'lower': _nearest(estimates, tail), 'upper': _nearest(estimates, 1 - tail)}


def report(holdout, baseline_index, treatment_index, *, bins=10, seed=0, resamples=1000, confidence=.95):
    _config(bins, seed, resamples, confidence)
    rows = paired_rows(holdout, baseline_index, treatment_index)
    values = [r['difference'] for r in rows if r['difference'] is not None]
    positive = sum(v > 0 for v in values)
    negative = sum(v < 0 for v in values)
    zeros = len(values) - positive - negative
    half = len(values) // 2
    first, last = values[:half], values[half:]
    return {'format_version': 1, 'baseline_index': baseline_index, 'treatment_index': treatment_index,
            'total': len(rows), 'valid': len(values), 'excluded': len(rows)-len(values),
            'baseline_missing': sum(r['baseline'] is None for r in rows),
            'treatment_missing': sum(r['treatment'] is None for r in rows),
            'both_missing': sum(r['baseline'] is None and r['treatment'] is None for r in rows),
            'moments': _moments(values), 'signs': {'positive': positive, 'negative': negative, 'zero': zeros,
            'positive_fraction': positive / len(values) if values else None,
            'negative_fraction': negative / len(values) if values else None,
            'zero_fraction': zeros / len(values) if values else None},
            'serial': _serial(rows), 'first_half_mean': statistics.fmean(first) if first else None,
            'last_half_mean': statistics.fmean(last) if first else None,
            'half_mean_shift': statistics.fmean(last) - statistics.fmean(first) if first else None,
            'histogram': _histogram(values, bins), 'ecdf': _ecdf(values), 'running': _running(rows),
            'bootstrap': {**_bootstrap(values, seed, resamples, confidence), 'seed': str(seed),
                          'resamples': resamples, 'confidence': confidence, 'method': 'percentile-nearest-rank',
                          'rng': 'python-random-v1', 'python_implementation': platform.python_implementation(),
                          'python_version': platform.python_version()}}


def write_running(result, output):
    writer = csv.DictWriter(output, fieldnames=('seed', 'difference', 'valid_so_far', 'mean_so_far'), lineterminator='\n')
    writer.writeheader()
    writer.writerows(result['running'])


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('report', 'running-csv'):
        raise SystemExit('usage: python -m tools.experiment.paired_distribution report|running-csv')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    result = report(**request)
    if sys.argv[1] == 'running-csv':
        write_running(result, sys.stdout)
    else:
        json.dump(result, sys.stdout, allow_nan=False, indent=2)
        sys.stdout.write('\n')


if __name__ == '__main__':
    main()
