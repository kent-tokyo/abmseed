"""Audit observed time-series data before model calibration or validation.

Diagnostics are descriptive, not evidence that a dataset is scientifically valid.
"""
import csv
import io
import math
import re
import statistics

_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
_MAX_ROWS = 10_000
_MAX_METRICS = 100
_MAX_TICK = 1_000_000
_MAX_VALUE = 1e100
_CODES = (
    'empty_dataset', 'invalid_record', 'invalid_tick', 'invalid_metric',
    'missing_value', 'invalid_value', 'invalid_weight', 'duplicate_observation',
    'out_of_order', 'missing_expected_metric', 'unexpected_metric',
    'insufficient_observations', 'constant_series', 'below_minimum',
    'above_maximum', 'negative_value', 'irregular_interval', 'missing_interval',
    'excessive_change', 'robust_outlier', 'missing_shared_tick',
)


def _name(value):
    return isinstance(value, str) and bool(_NAME.fullmatch(value))


def _number(value):
    if type(value) not in (int, float):
        return None
    try:
        x = float(value)
    except OverflowError:
        return None
    if not math.isfinite(x) or abs(x) > _MAX_VALUE or (type(value) is int and int(x) != value):
        return None
    return x


def _names(value, key):
    if not isinstance(value, list) or len(value) > _MAX_METRICS or any(not _name(x) for x in value) or len(set(value)) != len(value):
        raise ValueError(f'{key} must be a list of unique metric identifiers')
    return value[:]


def _policy(policy):
    if policy is None:
        policy = {}
    keys = {'expected_metrics', 'min_count', 'expected_interval', 'nonnegative_metrics', 'bounds', 'max_change', 'outlier_threshold', 'shared_timeline'}
    if not isinstance(policy, dict) or set(policy) - keys:
        raise ValueError('unknown audit policy')
    expected = _names(policy.get('expected_metrics', []), 'expected_metrics')
    nonnegative = _names(policy.get('nonnegative_metrics', []), 'nonnegative_metrics')
    minimum = policy.get('min_count', 2)
    if type(minimum) is not int or not 1 <= minimum <= _MAX_ROWS:
        raise ValueError('min_count must be an integer between 1 and 10000')
    interval = policy.get('expected_interval')
    if interval is not None and (type(interval) is not int or not 1 <= interval <= _MAX_TICK):
        raise ValueError('expected_interval must be a positive integer')
    shared = policy.get('shared_timeline', False)
    if type(shared) is not bool:
        raise ValueError('shared_timeline must be boolean')
    bounds = policy.get('bounds', {})
    if not isinstance(bounds, dict) or len(bounds) > _MAX_METRICS:
        raise ValueError('invalid bounds')
    clean_bounds = {}
    for key, value in bounds.items():
        if not _name(key) or not isinstance(value, list) or len(value) != 2:
            raise ValueError('bounds must map metric identifiers to [minimum, maximum]')
        low = None if value[0] is None else _number(value[0])
        high = None if value[1] is None else _number(value[1])
        if (value[0] is not None and low is None) or (value[1] is not None and high is None) or (low is not None and high is not None and low > high):
            raise ValueError('invalid bounds')
        clean_bounds[key] = [low, high]
    changes = policy.get('max_change', {})
    if not isinstance(changes, dict) or len(changes) > _MAX_METRICS:
        raise ValueError('invalid maximum change')
    clean_changes = {}
    for key, value in changes.items():
        number = _number(value)
        if not _name(key) or number is None or number < 0:
            raise ValueError('invalid maximum change')
        clean_changes[key] = number
    threshold = policy.get('outlier_threshold')
    if threshold is not None:
        threshold = _number(threshold)
        if threshold is None or threshold <= 0:
            raise ValueError('outlier_threshold must be positive')
    return {'expected_metrics': expected, 'min_count': minimum, 'expected_interval': interval,
            'nonnegative_metrics': nonnegative, 'bounds': clean_bounds, 'max_change': clean_changes,
            'outlier_threshold': threshold, 'shared_timeline': shared}


def audit(records, policy=None):
    """Return deterministic diagnostics for tick/metric/value observation rows.

    Input values are never changed. Malformed rows produce issues instead of
    being silently converted. Policy errors and resource-limit errors raise.
    """
    config = _policy(policy)
    if not isinstance(records, list) or len(records) > _MAX_ROWS:
        raise ValueError('records must be a list of at most 10000 rows')
    issues = []
    series = {}
    seen = set()
    series_seen = set()
    last_tick = {}

    def add(code, severity, metric=None, tick=None, row=None, detail=None):
        issues.append({'code': code, 'severity': severity, 'metric': metric, 'tick': tick, 'row': row, 'detail': detail or {}})

    if not records:
        add('empty_dataset', 'error')
    for index, record in enumerate(records):
        if not isinstance(record, dict) or set(record) - {'tick', 'metric', 'value', 'weight'} or not {'tick', 'metric'} <= set(record):
            add('invalid_record', 'error', row=index)
            continue
        tick, metric = record['tick'], record['metric']
        valid_tick = type(tick) is int and 0 <= tick <= _MAX_TICK
        valid_metric = _name(metric)
        if not valid_tick:
            add('invalid_tick', 'error', row=index)
        if not valid_metric:
            add('invalid_metric', 'error', row=index)
        if not valid_tick or not valid_metric:
            continue
        if metric not in series:
            if len(series) >= _MAX_METRICS:
                raise ValueError('too many metrics')
            series[metric] = []
        if config['expected_metrics'] and metric not in config['expected_metrics']:
            add('unexpected_metric', 'warning', metric, tick, index)
        if metric in last_tick and tick < last_tick[metric]:
            add('out_of_order', 'warning', metric, tick, index, {'previous_tick': last_tick[metric]})
        last_tick[metric] = tick
        key = (metric, tick)
        duplicate = key in seen
        if duplicate:
            add('duplicate_observation', 'warning', metric, tick, index)
        seen.add(key)
        value = record.get('value')
        number = _number(value)
        if value is None:
            add('missing_value', 'error', metric, tick, index)
        elif number is None:
            add('invalid_value', 'error', metric, tick, index)
        if 'weight' in record:
            weight = _number(record['weight'])
            if weight is None or weight <= 0:
                add('invalid_weight', 'error', metric, tick, index)
        if number is not None:
            low, high = config['bounds'].get(metric, [None, None])
            if low is not None and number < low:
                add('below_minimum', 'warning', metric, tick, index, {'minimum': low})
            if high is not None and number > high:
                add('above_maximum', 'warning', metric, tick, index, {'maximum': high})
            if metric in config['nonnegative_metrics'] and number < 0:
                add('negative_value', 'warning', metric, tick, index)
            if key not in series_seen:
                series[metric].append((tick, number, index))
                series_seen.add(key)
    for metric in config['expected_metrics']:
        if metric not in series:
            add('missing_expected_metric', 'warning', metric)
    all_ticks = sorted({tick for rows in series.values() for tick, _, _ in rows}) if config['shared_timeline'] else []
    for metric in sorted(series):
        rows = sorted(series[metric])
        if len(rows) < config['min_count']:
            add('insufficient_observations', 'warning', metric, detail={'count': len(rows), 'minimum': config['min_count']})
        if len(rows) >= 2 and all(row[1] == rows[0][1] for row in rows):
            add('constant_series', 'warning', metric, detail={'count': len(rows)})
        interval = config['expected_interval']
        differences = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
        if interval is None and len(set(differences)) > 1:
            add('irregular_interval', 'warning', metric, detail={'intervals': sorted(set(differences))[:10]})
        for a, b in zip(rows, rows[1:]):
            delta = b[0] - a[0]
            if interval is not None and delta != interval:
                add('irregular_interval', 'warning', metric, b[0], b[2], {'previous_tick': a[0], 'expected': interval, 'actual': delta})
            if interval is not None and delta > interval:
                add('missing_interval', 'warning', metric, b[0], b[2], {'previous_tick': a[0], 'missing_grid_points': (delta - 1) // interval})
            limit = config['max_change'].get(metric)
            if limit is not None and abs(b[1] - a[1]) > limit:
                add('excessive_change', 'warning', metric, b[0], b[2], {'previous_tick': a[0], 'maximum': limit})
        threshold = config['outlier_threshold']
        if threshold is not None and len(rows) >= 3:
            median = statistics.median(r[1] for r in rows)
            mad = statistics.median(abs(r[1] - median) for r in rows)
            for tick, value, index in rows:
                deviation = abs(value - median)
                if (mad == 0 and deviation > 0) or (mad > 0 and deviation / mad > threshold):
                    add('robust_outlier', 'warning', metric, tick, index, {'median': median, 'mad': mad})
        if config['shared_timeline']:
            present = {r[0] for r in rows}
            missing = [tick for tick in all_ticks if tick not in present]
            if missing:
                add('missing_shared_tick', 'warning', metric, detail={'count': len(missing), 'first_ticks': missing[:10]})
    counts = {code: 0 for code in _CODES}
    for issue in issues:
        counts[issue['code']] += 1
    return {'version': 1, 'policy': config, 'rows': len(records), 'metrics': sorted(series),
            'issues': issues, 'counts': counts,
            'errors': sum(x['severity'] == 'error' for x in issues),
            'warnings': sum(x['severity'] == 'warning' for x in issues)}


def issues_csv(report):
    """Return a spreadsheet-safe CSV of diagnostics (without raw values)."""
    if not isinstance(report, dict) or not isinstance(report.get('issues'), list):
        raise ValueError('invalid audit report')
    stream = io.StringIO(newline='')
    fields = ['code', 'severity', 'metric', 'tick', 'row']
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    for item in report['issues']:
        if not isinstance(item, dict) or item.get('code') not in _CODES or item.get('severity') not in ('error', 'warning'):
            raise ValueError('invalid issue')
        metric = item.get('metric')
        tick, row = item.get('tick'), item.get('row')
        if metric is not None and not _name(metric):
            raise ValueError('invalid issue metric')
        if tick is not None and (type(tick) is not int or not 0 <= tick <= _MAX_TICK):
            raise ValueError('invalid issue tick')
        if row is not None and (type(row) is not int or not 0 <= row < _MAX_ROWS):
            raise ValueError('invalid issue row')
        writer.writerow({key: item.get(key) for key in fields})
    return stream.getvalue()
