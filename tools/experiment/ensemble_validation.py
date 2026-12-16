"""Unweighted probabilistic validation for finite ensemble predictions.

Inputs are matched observations and members. No missing values are removed.
"""
import csv
from decimal import Decimal, localcontext
import io
import math

_ZERO = Decimal(0)
_ONE = Decimal(1)
_MAX = Decimal('1e100')
_MAX_CASES = 2000
_MAX_MEMBERS = 500
_MAX_VALUES = 100_000


def _number(value):
    if type(value) not in (int, float):
        raise ValueError('expected a finite number')
    if type(value) is float and not math.isfinite(value):
        raise ValueError('expected a finite number')
    x = Decimal(str(value))
    if x.copy_abs() > _MAX:
        raise ValueError('number magnitude exceeds 1e100')
    return x


def _float(value):
    if value is None:
        return None
    try:
        out = float(value)
    except (OverflowError, ValueError):
        return None
    return out if math.isfinite(out) and (out != 0 or value == 0) else None


def _levels(values, name):
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 20:
        raise ValueError(f'{name} must contain 1 to 20 levels')
    result = [_number(x) for x in values]
    if any(not 0 < x < 1 for x in result) or any(a >= b for a, b in zip(result, result[1:])):
        raise ValueError(f'{name} must be strictly increasing within (0, 1)')
    return result


def _input(cases):
    if not isinstance(cases, list) or not 1 <= len(cases) <= _MAX_CASES:
        raise ValueError('expected 1 to 2000 cases')
    parsed, count = [], 0
    for case in cases:
        if not isinstance(case, dict) or set(case) != {'observed', 'members'}:
            raise ValueError('each case must contain observed and members')
        members = case['members']
        if not isinstance(members, list) or not 1 <= len(members) <= _MAX_MEMBERS:
            raise ValueError('expected 1 to 500 members per case')
        count += len(members)
        if count > _MAX_VALUES:
            raise ValueError('ensemble exceeds member budget')
        parsed.append((_number(case['observed']), sorted(_number(x) for x in members)))
    return parsed


def _mean(values):
    return sum(values, _ZERO) / len(values)


def _quantile(ordered, level):
    position = (len(ordered) - 1) * level
    lo = int(position)
    fraction = position - lo
    return ordered[lo] if lo == len(ordered) - 1 else ordered[lo] + fraction * (ordered[lo + 1] - ordered[lo])


def _case(observed, members, quantiles, levels):
    n = len(members)
    mean = _mean(members)
    error = mean - observed
    variance = _mean([(x - mean) ** 2 for x in members])
    sample_spread = None if n < 2 else (variance * n / (n - 1)).sqrt()
    # Each sorted adjacent difference is counted once for every crossing pair.
    pair_sum = sum(((members[i + 1] - members[i]) * (i + 1) * (n - i - 1) for i in range(n - 1)), _ZERO)
    first = _mean([abs(x - observed) for x in members])
    crps = first - pair_sum / (n * n)
    fair = None if n < 2 else first - pair_sum / (n * (n - 1))
    qs = []
    for q in quantiles:
        value = _quantile(members, q)
        difference = observed - value
        loss = q * difference if difference >= 0 else (q - 1) * difference
        qs.append({'level': q, 'value': value, 'pinball_loss': loss})
    intervals = []
    for level in levels:
        alpha = _ONE - level
        lower, upper = _quantile(members, alpha / 2), _quantile(members, _ONE - alpha / 2)
        below, above = observed < lower, observed > upper
        score = upper - lower
        if below:
            score += 2 * (lower - observed) / alpha
        elif above:
            score += 2 * (observed - upper) / alpha
        intervals.append({'level': level, 'lower': lower, 'upper': upper,
                          'width': upper - lower, 'covered': not (below or above),
                          'below': below, 'above': above, 'interval_score': score})
    return {'observed': observed, 'member_count': n, 'mean': mean, 'error': error,
            'absolute_error': abs(error), 'squared_error': error * error,
            'population_spread': variance.sqrt(), 'sample_spread': sample_spread,
            'crps': crps, 'fair_crps': fair, 'quantiles': qs, 'intervals': intervals}


def _convert(value):
    if isinstance(value, Decimal):
        return _float(value)
    if isinstance(value, list):
        return [_convert(v) for v in value]
    if isinstance(value, dict):
        return {k: _convert(v) for k, v in value.items()}
    return value


def evaluate(cases, *, quantiles=(0.1, 0.5, 0.9), intervals=(0.5, 0.9)):
    """Score matched observations against ensembles without dropping cases."""
    data = _input(cases)
    qs, levels = _levels(quantiles, 'quantiles'), _levels(intervals, 'intervals')
    with localcontext() as ctx:
        ctx.prec = 450
        rows = [_case(y, xs, qs, levels) for y, xs in data]
        rms_error = _mean([r['squared_error'] for r in rows]).sqrt()
        rms_spread = _mean([r['population_spread'] ** 2 for r in rows]).sqrt()
        summary = {'cases': len(rows), 'mean_error': _mean([r['error'] for r in rows]),
                   'mae': _mean([r['absolute_error'] for r in rows]), 'rmse': rms_error,
                   'mean_population_spread': _mean([r['population_spread'] for r in rows]),
                   'rms_population_spread': rms_spread,
                   'spread_skill_ratio': rms_spread / rms_error if rms_error else None,
                   'mean_crps': _mean([r['crps'] for r in rows]),
                   'mean_fair_crps': _mean([r['fair_crps'] for r in rows]) if all(r['fair_crps'] is not None for r in rows) else None,
                   'quantiles': [], 'intervals': []}
        for i, q in enumerate(qs):
            summary['quantiles'].append({'level': q, 'mean_pinball_loss': _mean([r['quantiles'][i]['pinball_loss'] for r in rows])})
        for i, level in enumerate(levels):
            items = [r['intervals'][i] for r in rows]
            coverage = Decimal(sum(x['covered'] for x in items)) / len(items)
            summary['intervals'].append({'level': level, 'coverage': coverage,
                'coverage_gap': coverage - level, 'mean_width': _mean([x['width'] for x in items]),
                'below_fraction': Decimal(sum(x['below'] for x in items)) / len(items),
                'above_fraction': Decimal(sum(x['above'] for x in items)) / len(items),
                'mean_interval_score': _mean([x['interval_score'] for x in items])})
        lengths = {len(xs) for _, xs in data}
        histogram = None
        if len(lengths) == 1:
            m = lengths.pop()
            counts = [_ZERO] * (m + 1)
            for observed, members in data:
                less = sum(x < observed for x in members)
                equal = sum(x == observed for x in members)
                for rank in range(less, less + equal + 1):
                    counts[rank] += _ONE / (equal + 1)
            histogram = [{'rank': i, 'count': count, 'frequency': count / len(rows)} for i, count in enumerate(counts)]
        return _convert({'version': 1, 'cases': rows, 'summary': summary, 'rank_histogram': histogram})


def evaluate_calibration(record, candidate_id, metric, **kwargs):
    """Replay an existing observed-calibration record, then score one metric."""
    if type(candidate_id) is not int or candidate_id < 0 or not isinstance(metric, str):
        raise ValueError('invalid candidate or metric')
    from . import observed_calibration
    checked = observed_calibration.check(record)
    candidate = next((r for r in checked['results'] if r['candidate']['id'] == candidate_id), None)
    if candidate is None:
        raise ValueError('candidate not found')
    cases = [{'observed': row['value'], 'members': row['predictions']} for row in candidate['rows'] if row['metric'] == metric]
    if not cases:
        raise ValueError('metric not found')
    # Weights in the calibration record are intentionally not applied.
    return evaluate(cases, **kwargs)


def cases_csv(report):
    """Export fixed, numeric per-case metrics; undefined values are blank."""
    if not isinstance(report, dict) or type(report.get('version')) is not int or report['version'] != 1 or not isinstance(report.get('cases'), list) or not 1 <= len(report['cases']) <= _MAX_CASES:
        raise ValueError('invalid report')
    fields = ['observed', 'member_count', 'mean', 'error', 'absolute_error', 'squared_error', 'population_spread', 'sample_spread', 'crps', 'fair_crps']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['case'] + fields, lineterminator='\n')
    writer.writeheader()
    for i, row in enumerate(report['cases']):
        if not isinstance(row, dict) or any(field not in row for field in fields):
            raise ValueError('invalid case')
        for field in fields:
            x = row[field]
            if x is not None:
                try:
                    valid = type(x) in (int, float) and math.isfinite(x)
                except OverflowError:
                    valid = False
                if not valid:
                    raise ValueError('invalid numeric result')
        writer.writerow({'case': i, **{field: row[field] for field in fields}})
    return stream.getvalue()
