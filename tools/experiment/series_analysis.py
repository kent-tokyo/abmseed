"""Bounded operations for irregular simulation time series with missing values."""
from bisect import bisect_right
import json
import math
import statistics
import sys

from .digest import load_json

MAX_ROWS = 100_000
MAX_WINDOW_WORK = 3_000_000
MAX_VALUE = 1e100


def _number(value, name):
    if type(value) not in (int, float):
        raise ValueError(f'{name} must be a finite number')
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f'{name} outside supported range') from None
    if not math.isfinite(result) or abs(result) > MAX_VALUE:
        raise ValueError(f'{name} outside supported range')
    return result


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} outside supported range')
    return value


def _rows(series):
    if type(series) is not list or len(series) > MAX_ROWS:
        raise ValueError('series must be an array of at most 100000 rows')
    result = []
    previous = -1
    for row in series:
        if type(row) is not dict or set(row) != {'tick', 'value'}:
            raise ValueError('row must contain tick and value')
        tick = _integer(row['tick'], 'tick', 0, 2**32 - 1)
        if tick <= previous:
            raise ValueError('ticks must be strictly increasing')
        previous = tick
        result.append({'tick': tick, 'value': None if row['value'] is None else _number(row['value'], 'value')})
    return result


def _out(rows, values):
    return [{'tick': row['tick'], 'value': value} for row, value in zip(rows, values)]


def lag(series, periods=1):
    rows = _rows(series)
    _integer(periods, 'periods', 0, MAX_ROWS)
    return _out(rows, [rows[i-periods]['value'] if i >= periods else None for i in range(len(rows))])


def difference(series, periods=1):
    rows = _rows(series)
    _integer(periods, 'periods', 1, MAX_ROWS)
    return _out(rows, [rows[i]['value'] - rows[i-periods]['value'] if i >= periods and
                      rows[i]['value'] is not None and rows[i-periods]['value'] is not None else None
                      for i in range(len(rows))])


def percent_change(series, periods=1):
    rows = _rows(series)
    _integer(periods, 'periods', 1, MAX_ROWS)
    values = []
    for i, row in enumerate(rows):
        old = rows[i-periods]['value'] if i >= periods else None
        value = row['value']
        if old is None or old == 0 or value is None:
            values.append(None)
        else:
            # Percent changes beyond the numeric range are undefined.
            change = (value / old - 1) * 100
            values.append(change if math.isfinite(change) else None)
    return _out(rows, values)


def cumulative_sum(series):
    rows = _rows(series)
    total = correction = 0.0
    result = []
    for row in rows:
        value = row['value']
        if value is None:
            result.append(None)
            continue
        updated = total + value
        correction += (total - updated) + value if abs(total) >= abs(value) else (value - updated) + total
        total = updated
        result.append(total + correction)
    return _out(rows, result)


def running_mean(series):
    rows = _rows(series)
    totals = cumulative_sum(rows)
    count = 0
    values = []
    for row, total in zip(rows, totals):
        if row['value'] is None:
            values.append(None)
        else:
            count += 1
            values.append(total['value'] / count)
    return _out(rows, values)


def _rolling(series, window, minimum, operation):
    rows = _rows(series)
    _integer(window, 'window', 1, MAX_ROWS)
    _integer(minimum, 'minimum', 1, window)
    if len(rows) * min(window, len(rows)) > MAX_WINDOW_WORK:
        raise ValueError('rolling work limit exceeded')
    result = []
    for i in range(len(rows)):
        values = [row['value'] for row in rows[max(0, i-window+1):i+1] if row['value'] is not None]
        result.append(operation(values) if len(values) >= minimum else None)
    return _out(rows, result)


def rolling_mean(series, window, minimum=1):
    return _rolling(series, window, minimum, statistics.fmean)


def rolling_stddev(series, window, minimum=2):
    if type(minimum) is int and minimum < 2:
        raise ValueError('sample standard deviation requires minimum >= 2')
    return _rolling(series, window, minimum, statistics.stdev)


def rolling_min(series, window, minimum=1):
    return _rolling(series, window, minimum, min)


def rolling_max(series, window, minimum=1):
    return _rolling(series, window, minimum, max)


def exponential_mean(series, alpha):
    rows = _rows(series)
    alpha = _number(alpha, 'alpha')
    if not 0 < alpha <= 1:
        raise ValueError('alpha must be in (0, 1]')
    current = None
    result = []
    for row in rows:
        value = row['value']
        if value is None:
            result.append(None)
            continue
        current = value if current is None else alpha * value + (1-alpha) * current
        result.append(current)
    return _out(rows, result)


def minmax(series):
    rows = _rows(series)
    values = [r['value'] for r in rows if r['value'] is not None]
    if not values or min(values) == max(values):
        return _out(rows, [None]*len(rows))
    low, high = min(values), max(values)
    return _out(rows, [(r['value']-low)/(high-low) if r['value'] is not None else None for r in rows])


def zscore(series):
    rows = _rows(series)
    values = [r['value'] for r in rows if r['value'] is not None]
    if not values:
        return _out(rows, [None]*len(rows))
    mean, sd = statistics.fmean(values), statistics.pstdev(values)
    return _out(rows, [(r['value']-mean)/sd if r['value'] is not None and sd else None for r in rows])


def interpolate(series):
    rows = _rows(series)
    values = [r['value'] for r in rows]
    previous = None
    for i, row in enumerate(rows):
        if row['value'] is None:
            continue
        if previous is not None:
            a = rows[previous]
            for j in range(previous+1, i):
                fraction = (rows[j]['tick']-a['tick'])/(row['tick']-a['tick'])
                values[j] = a['value'] * (1-fraction) + row['value'] * fraction
        previous = i
    return _out(rows, values)


def forward_fill(series, max_gap):
    rows = _rows(series)
    _integer(max_gap, 'max_gap', 0, 2**32-1)
    previous = None
    values = []
    for row in rows:
        if row['value'] is not None:
            previous = row
        values.append(row['value'] if row['value'] is not None else
                      (previous['value'] if previous is not None and row['tick']-previous['tick'] <= max_gap else None))
    return _out(rows, values)


def backward_fill(series, max_gap):
    rows = _rows(series)
    _integer(max_gap, 'max_gap', 0, 2**32-1)
    following, values = None, [None]*len(rows)
    for i in range(len(rows)-1, -1, -1):
        row = rows[i]
        if row['value'] is not None:
            following = row
        values[i] = row['value'] if row['value'] is not None else (
            following['value'] if following is not None and following['tick']-row['tick'] <= max_gap else None)
    return _out(rows, values)


def resample_last(series, ticks, max_gap):
    rows = _rows(series)
    _integer(max_gap, 'max_gap', 0, 2**32-1)
    if type(ticks) is not list or len(ticks) > MAX_ROWS:
        raise ValueError('ticks must be an array')
    times = [_integer(t, 'tick', 0, 2**32-1) for t in ticks]
    if any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError('ticks must be strictly increasing')
    source = [row['tick'] for row in rows]
    result = []
    for tick in times:
        i = bisect_right(source, tick)-1
        row = rows[i] if i >= 0 else None
        result.append({'tick': tick, 'value': row['value'] if row is not None and tick-row['tick'] <= max_gap else None})
    return result


def derivative(series):
    rows = _rows(series)
    values = [None]*len(rows)
    for i in range(1, len(rows)):
        a, b = rows[i-1], rows[i]
        if a['value'] is not None and b['value'] is not None:
            values[i] = (b['value']-a['value'])/(b['tick']-a['tick'])
    return _out(rows, values)


def cumulative_integral(series):
    rows = _rows(series)
    total = 0.0
    result = []
    for i, row in enumerate(rows):
        if row['value'] is None:
            result.append(None)
            continue
        if i and rows[i-1]['value'] is not None:
            total += (row['value']/2 + rows[i-1]['value']/2)*(row['tick']-rows[i-1]['tick'])
        result.append(total)
    return _out(rows, result)


def crossings(series, threshold, direction='both'):
    rows = _rows(series)
    threshold = _number(threshold, 'threshold')
    if direction not in ('up', 'down', 'both'):
        raise ValueError('direction must be up, down, or both')
    result = []
    for a, b in zip(rows, rows[1:]):
        x, y = a['value'], b['value']
        if x is None or y is None:
            continue
        kind = 'up' if x < threshold <= y else ('down' if x > threshold >= y else None)
        if kind and direction in ('both', kind):
            result.append({'previous_tick': a['tick'], 'tick': b['tick'], 'direction': kind})
    return result


def _extrema(series, higher):
    rows = _rows(series)
    result = []
    for a, b, c in zip(rows, rows[1:], rows[2:]):
        if any(r['value'] is None for r in (a, b, c)):
            continue
        is_peak = b['value'] > a['value'] and b['value'] > c['value']
        is_trough = b['value'] < a['value'] and b['value'] < c['value']
        if is_peak if higher else is_trough:
            result.append(b)
    return result


def peaks(series):
    return _extrema(series, True)


def troughs(series):
    return _extrema(series, False)


def autocorrelation(series, periods=1):
    rows = _rows(series)
    _integer(periods, 'periods', 1, MAX_ROWS)
    pairs = [(rows[i-periods]['value'], rows[i]['value']) for i in range(periods, len(rows))
             if rows[i-periods]['value'] is not None and rows[i]['value'] is not None]
    if len(pairs) < 2:
        return None
    x, y = zip(*pairs)
    if min(x) == max(x) or min(y) == max(y):
        return None
    # Scaling preserves tiny representable variations before covariance.
    xs = [(v - min(x)) / (max(x) - min(x)) for v in x]
    ys = [(v - min(y)) / (max(y) - min(y)) for v in y]
    return max(-1.0, min(1.0, statistics.correlation(xs, ys)))


def linear_trend(series):
    rows = [r for r in _rows(series) if r['value'] is not None]
    if len(rows) < 2:
        return None
    slope, intercept = statistics.linear_regression([r['tick'] for r in rows], [r['value'] for r in rows])
    return {'slope': slope, 'intercept': intercept, 'count': len(rows)}


def first_passage(series, threshold, direction='above'):
    rows = _rows(series)
    threshold = _number(threshold, 'threshold')
    if direction not in ('above', 'below'):
        raise ValueError('direction must be above or below')
    for row in rows:
        value = row['value']
        if value is not None and (value >= threshold if direction == 'above' else value <= threshold):
            return row
    return None


def longest_run(series, threshold, direction='above'):
    rows = _rows(series)
    threshold = _number(threshold, 'threshold')
    if direction not in ('above', 'below'):
        raise ValueError('direction must be above or below')
    best, current, start = None, 0, None
    for row in rows:
        value = row['value']
        matches = value is not None and (value >= threshold if direction == 'above' else value <= threshold)
        if not matches:
            current, start = 0, None
            continue
        if current == 0:
            start = row['tick']
        current += 1
        if best is None or current > best['count']:
            best = {'start_tick': start, 'end_tick': row['tick'], 'count': current}
    return best


_NAMES = ('lag', 'difference', 'percent_change', 'cumulative_sum', 'running_mean', 'rolling_mean',
          'rolling_stddev', 'rolling_min', 'rolling_max', 'exponential_mean', 'minmax', 'zscore',
          'interpolate', 'forward_fill', 'backward_fill', 'resample_last', 'derivative',
          'cumulative_integral', 'crossings', 'peaks', 'troughs', 'autocorrelation', 'linear_trend',
          'first_passage', 'longest_run')
_OPERATIONS = {name: globals()[name] for name in _NAMES}


def main():
    if len(sys.argv) != 2 or sys.argv[1].replace('-', '_') not in _OPERATIONS:
        raise SystemExit('usage: python -m tools.experiment.series_analysis OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    result = _OPERATIONS[sys.argv[1].replace('-', '_')](**request)
    json.dump(result, sys.stdout, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
