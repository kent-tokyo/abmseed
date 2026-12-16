"""Descriptive scores for paired observed and simulated continuous values.

All scores use the supplied pairs in order. Undefined scores are returned as
None; they are never silently computed after dropping invalid or zero values.
"""
from decimal import Decimal, localcontext
import csv
import io
import math

_MAX_PAIRS = 10_000
_MAX_ABS = Decimal('1e100')
_ZERO = Decimal(0)
_ONE = Decimal(1)


def _number(value):
    if type(value) not in (int, float):
        raise ValueError('values must be finite numbers')
    if type(value) is float and not math.isfinite(value):
        raise ValueError('values must be finite numbers')
    result = Decimal(str(value))
    if result.copy_abs() > _MAX_ABS:
        raise ValueError('value magnitude exceeds 1e100')
    return result


def _output(value):
    if value is None:
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) and (result != 0 or value == 0) else None


def _average(values):
    return sum(values, _ZERO) / len(values)


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [None] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        rank = Decimal(i + 1 + j) / 2
        for index in order[i:j]:
            result[index] = rank
        i = j
    return result


def _correlation(left, right):
    mean_left, mean_right = _average(left), _average(right)
    dl = [v - mean_left for v in left]
    dr = [v - mean_right for v in right]
    ss_left = sum((x * x for x in dl), _ZERO)
    ss_right = sum((x * x for x in dr), _ZERO)
    if not ss_left or not ss_right:
        return None
    result = sum((x * y for x, y in zip(dl, dr)), _ZERO) / (ss_left * ss_right).sqrt()
    return max(-_ONE, min(_ONE, result))


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def evaluate(observed, predicted, *, tolerance=None):
    """Return 26 continuous validation scores and pair metadata.

    MAPE is undefined if any observation is zero. sMAPE uses a zero
    contribution when both members of a pair are zero. Correlation and
    variance-based scores are undefined when their denominator is zero.
    """
    if not isinstance(observed, (list, tuple)) or not isinstance(predicted, (list, tuple)):
        raise ValueError('observed and predicted must be lists or tuples')
    if not 1 <= len(observed) <= _MAX_PAIRS or len(observed) != len(predicted):
        raise ValueError('expected equally sized arrays of 1 to 10000 pairs')
    obs = [_number(v) for v in observed]
    pred = [_number(v) for v in predicted]
    tol = None if tolerance is None else _number(tolerance)
    if tol is not None and tol < 0:
        raise ValueError('tolerance must be nonnegative')

    with localcontext() as context:
        context.prec = 450
        n = len(obs)
        count = Decimal(n)
        mean_o, mean_p = _average(obs), _average(pred)
        residuals = [p - o for o, p in zip(obs, pred)]
        absolute = [abs(x) for x in residuals]
        bias = _average(residuals)
        mae = _average(absolute)
        mse = _average([x * x for x in residuals])
        rmse = mse.sqrt()
        ordered = sorted(absolute)
        median = (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
        p90 = ordered[(9 * n + 9) // 10 - 1]  # nearest-rank percentile
        variance_o = _average([(x - mean_o) ** 2 for x in obs])
        variance_p = _average([(x - mean_p) ** 2 for x in pred])
        variance_e = _average([(x - bias) ** 2 for x in residuals])
        covariance = _average([(o - mean_o) * (p - mean_p) for o, p in zip(obs, pred)])
        pearson = _correlation(obs, pred)
        spearman = _correlation(_ranks(obs), _ranks(pred))
        mape = None if any(o == 0 for o in obs) else 100 * _average([abs(e / o) for o, e in zip(obs, residuals)])
        smape = 100 * _average([2 * abs(e) / (abs(o) + abs(p)) if o or p else _ZERO for o, p, e in zip(obs, pred, residuals)])
        wape = _ratio(100 * sum(absolute, _ZERO), sum((abs(o) for o in obs), _ZERO))
        r2 = None if not variance_o else _ONE - mse / variance_o
        explained = None if not variance_o else _ONE - variance_e / variance_o
        range_o = max(obs) - min(obs)
        nrmse_range = _ratio(rmse, range_o)
        nrmse_mean = _ratio(rmse, abs(mean_o))
        relative_bias = _ratio(100 * sum(residuals, _ZERO), sum(obs, _ZERO))
        agreement_den = sum(((abs(p - mean_o) + abs(o - mean_o)) ** 2 for o, p in zip(obs, pred)), _ZERO)
        agreement = None if not agreement_den else _ONE - sum((e * e for e in residuals), _ZERO) / agreement_den
        ccc = _ratio(2 * covariance, variance_o + variance_p + (mean_p - mean_o) ** 2)
        kge = None
        if pearson is not None and variance_o and mean_o:
            alpha = (variance_p / variance_o).sqrt()
            beta = mean_p / mean_o
            kge = _ONE - ((pearson - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2).sqrt()
        bias_fraction = _ratio(bias * bias, mse)
        variance_fraction = _ratio((variance_p.sqrt() - variance_o.sqrt()) ** 2, mse)
        # The residual component is computed directly from covariance; this
        # also works when either series is constant and correlation is undefined.
        covariance_fraction = _ratio(max(_ZERO, 2 * (variance_o.sqrt() * variance_p.sqrt() - covariance)), mse)
        coverage = None if tol is None else sum(e <= tol for e in absolute) / count
        scores = {
            'mean_observed': mean_o, 'mean_predicted': mean_p, 'bias': bias,
            'mae': mae, 'mse': mse, 'rmse': rmse,
            'median_absolute_error': median, 'maximum_absolute_error': max(absolute),
            'p90_absolute_error': p90, 'mape_percent': mape, 'smape_percent': smape,
            'wape_percent': wape, 'r_squared': r2, 'pearson_correlation': pearson,
            'spearman_correlation': spearman, 'explained_variance': explained,
            'nrmse_range': nrmse_range, 'nrmse_absolute_mean': nrmse_mean,
            'relative_bias_percent': relative_bias, 'index_of_agreement': agreement,
            'concordance_correlation': ccc, 'kling_gupta_efficiency': kge,
            'mse_bias_fraction': bias_fraction, 'mse_variance_fraction': variance_fraction,
            'mse_covariance_fraction': covariance_fraction, 'tolerance_coverage': coverage,
        }
        return {'version': 1, 'pairs': n, 'tolerance': _output(tol),
                'scores': {name: _output(value) for name, value in scores.items()}}


def metrics_csv(report):
    """Serialize a score report as metric,value rows; undefined cells are blank."""
    if not isinstance(report, dict) or type(report.get('version')) is not int or report['version'] != 1 or not isinstance(report.get('scores'), dict):
        raise ValueError('invalid report')
    names = set(evaluate([0], [0])['scores'])
    if set(report['scores']) != names:
        raise ValueError('invalid metric names')
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['metric', 'value'])
    for name, value in report['scores'].items():
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError('invalid metric value')
        writer.writerow([name, value])
    return stream.getvalue()
