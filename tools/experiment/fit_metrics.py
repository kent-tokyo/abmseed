"""Model-independent fit metrics for explicitly aligned observation pairs."""
import json
import math
import statistics
import sys

from .digest import load_json

MAX_ROWS = 100_000
MAX_VALUE = 1e100


def _number(value, name):
    if type(value) not in (int, float):
        raise ValueError(f'{name} must be a finite number or null')
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f'{name} exceeds supported range') from None
    if not math.isfinite(result) or abs(result) > MAX_VALUE or (type(value) is int and int(result) != value):
        raise ValueError(f'{name} exceeds supported range')
    return result


def _pairs(observed, predicted):
    if type(observed) is not list or type(predicted) is not list or len(observed) != len(predicted):
        raise ValueError('observed and predicted must be equally sized arrays')
    if len(observed) > MAX_ROWS:
        raise ValueError('too many observations')
    pairs = []
    for x, y in zip(observed, predicted):
        x = None if x is None else _number(x, 'observation')
        y = None if y is None else _number(y, 'prediction')
        if x is not None and y is not None:
            pairs.append((x, y))
    return pairs


def _errors(observed, predicted):
    return [y-x for x, y in _pairs(observed, predicted)]


def _bounded(value):
    return value if math.isfinite(value) else None


def _ratio(numerator, denominator):
    if denominator == 0:
        return None
    return _bounded(numerator / denominator)


def _ratio_squares(numerator, denominator):
    num, den = math.hypot(*numerator), math.hypot(*denominator)
    if den == 0:
        return None
    ratio = num / den
    if not math.isfinite(ratio) or ratio > math.sqrt(sys.float_info.max):
        return None
    return ratio * ratio


def _summarize_errors(observed, predicted, operation, *, minimum=1):
    """Apply an error statistic only when enough matched pairs exist."""
    errors = _errors(observed, predicted)
    return operation(errors) if len(errors) >= minimum else None


def residuals(observed, predicted):
    return _errors(observed, predicted)


def mean_error(observed, predicted):
    return _summarize_errors(observed, predicted, statistics.fmean)


def median_error(observed, predicted):
    return _summarize_errors(observed, predicted, statistics.median)


def mean_absolute_error(observed, predicted):
    return _summarize_errors(observed, predicted, lambda errors: statistics.fmean(abs(e) for e in errors))


def median_absolute_error(observed, predicted):
    return _summarize_errors(observed, predicted, lambda errors: statistics.median(abs(e) for e in errors))


def maximum_absolute_error(observed, predicted):
    return _summarize_errors(observed, predicted, lambda errors: max(map(abs, errors)))


def mean_squared_error(observed, predicted):
    return _summarize_errors(observed, predicted, lambda errors: statistics.fmean(e*e for e in errors))


def root_mean_squared_error(observed, predicted):
    return _summarize_errors(observed, predicted, lambda errors: math.hypot(*errors)/math.sqrt(len(errors)))


def error_stddev(observed, predicted):
    return _summarize_errors(observed, predicted, statistics.stdev, minimum=2)


def mean_absolute_percentage_error(observed, predicted):
    pairs = _pairs(observed, predicted)
    if not pairs or any(x == 0 for x, _ in pairs):
        return None
    values = [abs((y-x)/x) for x, y in pairs]
    if any(not math.isfinite(v) for v in values):
        return None
    scale = max(values)
    if scale == 0:
        return 0.0
    return _bounded((statistics.fmean(v / scale for v in values) * scale) * 100)


def symmetric_absolute_percentage_error(observed, predicted):
    pairs = _pairs(observed, predicted)
    if not pairs:
        return None
    return 200*statistics.fmean(abs(y-x)/(abs(x)+abs(y)) if x or y else 0.0 for x, y in pairs)


def weighted_absolute_percentage_error(observed, predicted):
    pairs = _pairs(observed, predicted)
    if not pairs:
        return None
    ratio = _ratio(math.fsum(abs(y-x) for x, y in pairs), math.fsum(abs(x) for x, _ in pairs))
    return _bounded(100*ratio) if ratio is not None else None


def huber_loss(observed, predicted, delta=1.0):
    delta = _number(delta, 'delta')
    if delta <= 0:
        raise ValueError('delta must be positive')
    errors = _errors(observed, predicted)
    return statistics.fmean(.5*e*e if abs(e) <= delta else delta*(abs(e)-.5*delta) for e in errors) if errors else None


def pinball_loss(observed, predicted, quantile=0.5):
    q = _number(quantile, 'quantile')
    if not 0 < q < 1:
        raise ValueError('quantile must be strictly between zero and one')
    pairs = _pairs(observed, predicted)
    return statistics.fmean(max(q*(x-y), (q-1)*(x-y)) for x, y in pairs) if pairs else None


def mean_squared_log_error(observed, predicted):
    pairs = _pairs(observed, predicted)
    if any(x < 0 or y < 0 for x, y in pairs):
        raise ValueError('log error requires nonnegative values')
    return statistics.fmean((math.log1p(y)-math.log1p(x))**2 for x, y in pairs) if pairs else None


def root_mean_squared_log_error(observed, predicted):
    score = mean_squared_log_error(observed, predicted)
    return math.sqrt(score) if score is not None else None


def _center(values):
    # Shift before averaging to preserve representable differences near large offsets.
    base = values[0]
    shifted = [v-base for v in values]
    mean = statistics.fmean(shifted)
    return [v-mean for v in shifted]


def coefficient_of_determination(observed, predicted):
    pairs = _pairs(observed, predicted)
    if len(pairs) < 2:
        return None
    obs = [x for x, _ in pairs]
    ratio = _ratio_squares([y-x for x, y in pairs], _center(obs))
    return _bounded(1-ratio) if ratio is not None else None


def explained_variance(observed, predicted):
    pairs = _pairs(observed, predicted)
    if len(pairs) < 2:
        return None
    ratio = _ratio_squares(_center([y-x for x, y in pairs]), _center([x for x, _ in pairs]))
    return _bounded(1-ratio) if ratio is not None else None


def _correlation(x, y):
    if len(x) < 2 or min(x) == max(x) or min(y) == max(y):
        return None
    xmin, xmax, ymin, ymax = min(x), max(x), min(y), max(y)
    xs = [(v-xmin)/(xmax-xmin) for v in x]
    ys = [(v-ymin)/(ymax-ymin) for v in y]
    return max(-1.0, min(1.0, statistics.correlation(xs, ys)))


def pearson_correlation(observed, predicted):
    pairs = _pairs(observed, predicted)
    return _correlation([x for x, _ in pairs], [y for _, y in pairs])


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0]*len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        rank = (i+j-1)/2
        for k in order[i:j]:
            result[k] = rank
        i = j
    return result


def spearman_correlation(observed, predicted):
    pairs = _pairs(observed, predicted)
    return _correlation(_ranks([x for x, _ in pairs]), _ranks([y for _, y in pairs]))


def kendall_tau_b(observed, predicted):
    pairs = _pairs(observed, predicted)
    if len(pairs) > 2000:
        raise ValueError('Kendall calculation exceeds work limit')
    concordant = discordant = tie_x = tie_y = 0
    for i, (x, y) in enumerate(pairs):
        for a, b in pairs[i+1:]:
            if x == a and y == b:
                continue
            if x == a:
                tie_x += 1
            elif y == b:
                tie_y += 1
            elif (x < a) == (y < b):
                concordant += 1
            else:
                discordant += 1
    denominator = math.sqrt((concordant+discordant+tie_x)*(concordant+discordant+tie_y))
    return (concordant-discordant)/denominator if denominator else None


def concordance_correlation(observed, predicted):
    pairs = _pairs(observed, predicted)
    if len(pairs) < 2:
        return None
    base = pairs[0][0]
    x = [a-base for a, _ in pairs]
    y = [b-base for _, b in pairs]
    scale = max(map(abs, x+y))
    if scale == 0:
        return None
    x, y = [v/scale for v in x], [v/scale for v in y]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    cov = statistics.fmean((a-mx)*(b-my) for a, b in zip(x, y))
    denominator = statistics.pvariance(x) + statistics.pvariance(y) + (mx-my)**2
    return max(-1.0, min(1.0, 2*cov/denominator)) if denominator else None


def index_of_agreement(observed, predicted):
    pairs = _pairs(observed, predicted)
    if not pairs:
        return None
    obs = [x for x, _ in pairs]
    centered = _center(obs)
    # p-mean(o) = (p-o) + (o-mean(o)), preserving a large common offset.
    errors = [y-x for x, y in pairs]
    ratio = _ratio_squares(errors, [abs(e+c)+abs(c) for e, c in zip(errors, centered)])
    return max(0.0, min(1.0, 1-ratio)) if ratio is not None else None


def relative_absolute_error(observed, predicted):
    pairs = _pairs(observed, predicted)
    if not pairs:
        return None
    return _ratio(math.fsum(abs(y-x) for x, y in pairs), math.fsum(map(abs, _center([x for x, _ in pairs]))))


def relative_squared_error(observed, predicted):
    pairs = _pairs(observed, predicted)
    if not pairs:
        return None
    return _ratio_squares([y-x for x, y in pairs], _center([x for x, _ in pairs]))


def geometric_mean_absolute_error(observed, predicted):
    errors = [abs(e) for e in _errors(observed, predicted)]
    if not errors:
        return None
    if any(e == 0 for e in errors):
        return 0.0
    return math.exp(statistics.fmean(math.log(e) for e in errors))


def coverage(observed, predicted):
    pairs = _pairs(observed, predicted)
    return {'total': len(observed), 'valid': len(pairs), 'excluded': len(observed)-len(pairs),
            'observed_missing': sum(x is None for x in observed), 'predicted_missing': sum(y is None for y in predicted),
            'both_missing': sum(x is None and y is None for x, y in zip(observed, predicted))}


_NAMES = ('residuals', 'mean_error', 'median_error', 'mean_absolute_error', 'median_absolute_error',
          'maximum_absolute_error', 'mean_squared_error', 'root_mean_squared_error', 'error_stddev',
          'mean_absolute_percentage_error', 'symmetric_absolute_percentage_error', 'weighted_absolute_percentage_error',
          'huber_loss', 'pinball_loss', 'mean_squared_log_error', 'root_mean_squared_log_error',
          'coefficient_of_determination', 'explained_variance', 'pearson_correlation', 'spearman_correlation',
          'kendall_tau_b', 'concordance_correlation', 'index_of_agreement', 'relative_absolute_error',
          'relative_squared_error', 'geometric_mean_absolute_error', 'coverage')
_OPERATIONS = {name.replace('_', '-'): globals()[name] for name in _NAMES}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in _OPERATIONS:
        raise SystemExit('usage: python -m tools.experiment.fit_metrics OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    json.dump(_OPERATIONS[sys.argv[1]](**request), sys.stdout, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
