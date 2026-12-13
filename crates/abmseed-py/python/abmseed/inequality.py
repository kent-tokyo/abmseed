"""Descriptive distribution, inequality and poverty measures.

Values are nonnegative individual observations with equal population weight.
Undefined or unrepresentable results are returned as None.
"""
from __future__ import annotations

from decimal import Decimal, localcontext
from functools import wraps
import math
from typing import Any, Callable

_MAX_VALUES = 10_000
_LIMIT = Decimal('1e100')
_ZERO = Decimal(0)
_ONE = Decimal(1)


def _decimal(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def call(*args: Any, **kwargs: Any) -> Any:
        with localcontext() as ctx:
            ctx.prec = 450
            ctx.Emax = 5_000_000
            ctx.Emin = -5_000_000
            return fn(*args, **kwargs)
    return call


def _number(value: Any, *, negative: bool = False) -> Decimal:
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError('expected a finite number')
    result = Decimal(str(value))
    if result.copy_abs() > _LIMIT or (not negative and result < 0):
        raise ValueError('number outside allowed range')
    return result


def _values(values: list[float]) -> list[Decimal]:
    if not isinstance(values, list) or not 1 <= len(values) <= _MAX_VALUES:
        raise ValueError('expected 1 to 10000 values')
    return [_number(value) for value in values]


def _out(value: Decimal | None) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) and (result != 0 or value == 0) else None


def _probability(value: float) -> Decimal:
    result = _number(value)
    if result > 1:
        raise ValueError('probability must be in [0, 1]')
    return result


def _mean(data: list[Decimal]) -> Decimal:
    return sum(data, _ZERO) / len(data)


def _quantile(data: list[Decimal], q: Decimal) -> Decimal:
    ordered = sorted(data)
    position = (len(ordered) - 1) * q
    index = int(position)
    fraction = position - index
    return ordered[index] if index == len(ordered) - 1 else ordered[index] + fraction * (ordered[index + 1] - ordered[index])


def _theil(data: list[Decimal]) -> Decimal | None:
    average = _mean(data)
    if not average:
        return None
    return sum(((x / average) * (x / average).ln() for x in data if x), _ZERO) / len(data)


def _bottom(data: list[Decimal], fraction: Decimal, *, highest: bool = False) -> Decimal | None:
    total = sum(data, _ZERO)
    if not total:
        return None
    ordered = sorted(data, reverse=highest)
    position = fraction * len(data)
    count = int(position)
    amount = sum(ordered[:count], _ZERO)
    if count < len(data):
        amount += (position - count) * ordered[count]
    return amount / total


def _line(value: float) -> Decimal:
    line = _number(value)
    if not line:
        raise ValueError('poverty line must be positive')
    return line


def _fgt(data: list[Decimal], line: Decimal, alpha: Decimal) -> Decimal:
    return sum((((line - x) / line) ** alpha for x in data if x < line), _ZERO) / len(data)


@_decimal
def total(values: list[float]) -> float | None:
    return _out(sum(_values(values), _ZERO))


@_decimal
def mean(values: list[float]) -> float | None:
    return _out(_mean(_values(values)))


@_decimal
def median(values: list[float]) -> float | None:
    return _out(_quantile(_values(values), Decimal('.5')))


@_decimal
def quantile(values: list[float], probability: float) -> float | None:
    return _out(_quantile(_values(values), _probability(probability)))


@_decimal
def variance(values: list[float], *, ddof: int = 0) -> float | None:
    data = _values(values)
    if type(ddof) is not int or ddof not in (0, 1):
        raise ValueError('ddof must be 0 or 1')
    if len(data) <= ddof:
        return None
    average = _mean(data)
    return _out(sum(((x - average) ** 2 for x in data), _ZERO) / (len(data) - ddof))


@_decimal
def standard_deviation(values: list[float], *, ddof: int = 0) -> float | None:
    data = _values(values)
    if type(ddof) is not int or ddof not in (0, 1):
        raise ValueError('ddof must be 0 or 1')
    if len(data) <= ddof:
        return None
    average = _mean(data)
    return _out((sum(((x - average) ** 2 for x in data), _ZERO) / (len(data) - ddof)).sqrt())


@_decimal
def coefficient_of_variation(values: list[float]) -> float | None:
    data = _values(values)
    average = _mean(data)
    if not average:
        return None
    variance = sum(((x - average) ** 2 for x in data), _ZERO) / len(data)
    return _out(variance.sqrt() / average)


@_decimal
def zero_fraction(values: list[float]) -> float | None:
    data = _values(values)
    return _out(Decimal(sum(x == 0 for x in data)) / len(data))


@_decimal
def lorenz_curve(values: list[float]) -> list[tuple[float | None, float | None]] | None:
    data = sorted(_values(values))
    total = sum(data, _ZERO)
    if not total:
        return None
    result = [(0.0, 0.0)]
    cumulative = _ZERO
    for i, value in enumerate(data, 1):
        cumulative += value
        result.append((_out(Decimal(i) / len(data)), _out(cumulative / total)))
    return result


@_decimal
def generalized_lorenz_curve(values: list[float]) -> list[tuple[float | None, float | None]]:
    data = sorted(_values(values))
    result = [(0.0, 0.0)]
    cumulative = _ZERO
    for i, value in enumerate(data, 1):
        cumulative += value
        result.append((_out(Decimal(i) / len(data)), _out(cumulative / len(data))))
    return result


@_decimal
def gini(values: list[float]) -> float | None:
    data = sorted(_values(values))
    total = sum(data, _ZERO)
    if not total:
        return None
    numerator = 2 * sum((Decimal(i) * value for i, value in enumerate(data, 1)), _ZERO)
    value = numerator / (len(data) * total) - Decimal(len(data) + 1) / len(data)
    return _out(max(_ZERO, min(_ONE, value)))


@_decimal
def hoover(values: list[float]) -> float | None:
    data = _values(values)
    average = _mean(data)
    if not average:
        return None
    return _out(sum((abs(x - average) for x in data), _ZERO) / (2 * len(data) * average))


@_decimal
def relative_mean_deviation(values: list[float]) -> float | None:
    data = _values(values)
    average = _mean(data)
    return None if not average else _out(sum((abs(x - average) for x in data), _ZERO) / (len(data) * average))


@_decimal
def theil_t(values: list[float]) -> float | None:
    return _out(_theil(_values(values)))


@_decimal
def mean_log_deviation(values: list[float]) -> float | None:
    data = _values(values)
    average = _mean(data)
    if not average or any(x == 0 for x in data):
        return None
    return _out(sum(((average / x).ln() for x in data), _ZERO) / len(data))


@_decimal
def generalized_entropy(values: list[float], alpha: float) -> float | None:
    data = _values(values)
    order = _number(alpha, negative=True)
    if not -5 <= order <= 5:
        raise ValueError('alpha must be in [-5, 5]')
    average = _mean(data)
    if not average:
        return None
    if order == 1:
        return _out(_theil(data))
    if order == 0:
        if any(x == 0 for x in data):
            return None
        return _out(sum(((average / x).ln() for x in data), _ZERO) / len(data))
    if order < 0 and any(x == 0 for x in data):
        return None
    powered = sum(((x / average) ** order for x in data), _ZERO) / len(data)
    return _out((powered - 1) / (order * (order - 1)))


@_decimal
def atkinson(values: list[float], epsilon: float) -> float | None:
    data = _values(values)
    e = _number(epsilon)
    if e > 10:
        raise ValueError('epsilon must be in [0, 10]')
    average = _mean(data)
    if not average:
        return None
    if e == 0:
        return 0.0
    if e >= 1 and any(x == 0 for x in data):
        return 1.0
    if e == 1:
        equivalent = (sum((x.ln() for x in data), _ZERO) / len(data)).exp()
    else:
        power = 1 - e
        moment = sum((x ** power for x in data), _ZERO) / len(data)
        equivalent = (moment.ln() / power).exp()
    return _out(max(_ZERO, min(_ONE, 1 - equivalent / average)))


@_decimal
def bottom_share(values: list[float], fraction: float) -> float | None:
    return _out(_bottom(_values(values), _probability(fraction)))


@_decimal
def top_share(values: list[float], fraction: float) -> float | None:
    return _out(_bottom(_values(values), _probability(fraction), highest=True))


@_decimal
def palma_ratio(values: list[float]) -> float | None:
    data = _values(values)
    top = _bottom(data, Decimal('.1'), highest=True)
    bottom = _bottom(data, Decimal('.4'))
    return None if top is None or not bottom else _out(top / bottom)


@_decimal
def percentile_ratio(values: list[float], lower: float = .1, upper: float = .9) -> float | None:
    data = _values(values)
    low, high = _probability(lower), _probability(upper)
    if low >= high:
        raise ValueError('lower probability must be less than upper')
    denominator = _quantile(data, low)
    return None if not denominator else _out(_quantile(data, high) / denominator)


@_decimal
def income_range(values: list[float]) -> float | None:
    data = _values(values)
    return _out(max(data) - min(data))


@_decimal
def interquantile_range(values: list[float], lower: float = .25, upper: float = .75) -> float | None:
    data = _values(values)
    low, high = _probability(lower), _probability(upper)
    if low >= high:
        raise ValueError('lower probability must be less than upper')
    return _out(_quantile(data, high) - _quantile(data, low))


@_decimal
def poverty_count(values: list[float], line: float) -> int:
    data, threshold = _values(values), _line(line)
    return sum(x < threshold for x in data)


@_decimal
def poverty_headcount(values: list[float], line: float) -> float | None:
    return _out(_fgt(_values(values), _line(line), _ZERO))


@_decimal
def poverty_gap(values: list[float], line: float) -> float | None:
    return _out(_fgt(_values(values), _line(line), _ONE))


@_decimal
def poverty_gap_squared(values: list[float], line: float) -> float | None:
    return _out(_fgt(_values(values), _line(line), Decimal(2)))


@_decimal
def fgt_index(values: list[float], line: float, alpha: float) -> float | None:
    data, threshold, order = _values(values), _line(line), _number(alpha)
    if order > 10:
        raise ValueError('alpha must be in [0, 10]')
    return _out(_fgt(data, threshold, order))


@_decimal
def watts_poverty(values: list[float], line: float) -> float | None:
    data, threshold = _values(values), _line(line)
    if any(x == 0 for x in data):
        return None
    return _out(sum(((threshold / x).ln() for x in data if x < threshold), _ZERO) / len(data))


@_decimal
def theil_decomposition(values: list[float], groups: list[str]) -> dict[str, Any] | None:
    data = _values(values)
    if not isinstance(groups, list) or len(groups) != len(data) or any(type(g) is not str or not 1 <= len(g) <= 128 for g in groups):
        raise ValueError('one nonempty group label per value is required')
    if len(set(groups)) > 100:
        raise ValueError('at most 100 groups are supported')
    total = sum(data, _ZERO)
    if not total:
        return None
    average = _mean(data)
    grouped: dict[str, list[Decimal]] = {}
    for group, value in zip(groups, data):
        grouped.setdefault(group, []).append(value)
    within = between = _ZERO
    rows = []
    for label in sorted(grouped):
        subset = grouped[label]
        group_total = sum(subset, _ZERO)
        share = group_total / total
        group_mean = _mean(subset)
        group_theil = _theil(subset)
        contribution = _ZERO if group_theil is None else share * group_theil
        within += contribution
        if share:
            between += share * (group_mean / average).ln()
        rows.append({'group': label, 'count': len(subset), 'share': _out(share), 'mean': _out(group_mean),
                     'theil': _out(group_theil), 'within': _out(contribution)})
    return {'total': _out(_theil(data)), 'within': _out(within), 'between': _out(between), 'groups': rows}
