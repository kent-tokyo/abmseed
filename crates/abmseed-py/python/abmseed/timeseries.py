"""Descriptive time-series helpers for regularly sampled numeric observations.

Inputs contain finite values only; undefined or unrepresentable outputs are
None. Decimal intermediates reduce cancellation before conversion to floats.
"""
from __future__ import annotations

from decimal import Decimal, localcontext
from functools import wraps
import math
from typing import Any, Callable

_MAX_VALUES = 10_000
_MAX_WORK = 1_000_000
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


def _number(value: Any) -> Decimal:
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError('values must be finite numbers')
    if type(value) is int:
        try:
            converted = float(value)
        except OverflowError:
            raise ValueError('integer is not representable') from None
        if not math.isfinite(converted) or int(converted) != value:
            raise ValueError('integer is not exactly representable as a float')
    result = Decimal(str(value))
    if result.copy_abs() > _LIMIT:
        raise ValueError('value magnitude exceeds 1e100')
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


def _shift(value: int, n: int, *, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= n:
        raise ValueError('invalid lag')
    return value


def _window(value: int, n: int) -> int:
    if type(value) is not int or not 1 <= value <= n:
        raise ValueError('invalid window')
    if (n - value + 1) * value > _MAX_WORK:
        raise ValueError('rolling window work budget exceeded')
    return value


def _ddof(value: int) -> int:
    if type(value) is not int or value not in (0, 1):
        raise ValueError('ddof must be 0 or 1')
    return value


def _mean(values: list[Decimal]) -> Decimal:
    return sum(values, _ZERO) / len(values)


def _variance(values: list[Decimal], ddof: int) -> Decimal | None:
    if len(values) <= ddof:
        return None
    mean = _mean(values)
    return sum(((x - mean) ** 2 for x in values), _ZERO) / (len(values) - ddof)


def _quantile(values: list[Decimal], q: Decimal) -> Decimal:
    ordered = sorted(values)
    position = (len(values) - 1) * q
    index = int(position)
    fraction = position - index
    return ordered[index] if index == len(values) - 1 else ordered[index] + fraction * (ordered[index + 1] - ordered[index])


@_decimal
def lag(values: list[float], periods: int = 1, *, fill: float | None = None) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data))
    replacement = None if fill is None else _out(_number(fill))
    return [replacement] * k + [_out(x) for x in data[:len(data) - k]]


@_decimal
def lead(values: list[float], periods: int = 1, *, fill: float | None = None) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data))
    replacement = None if fill is None else _out(_number(fill))
    return [_out(x) for x in data[k:]] + [replacement] * k


@_decimal
def difference(values: list[float], periods: int = 1) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data), minimum=1)
    return [None] * k + [_out(data[i] - data[i - k]) for i in range(k, len(data))]


@_decimal
def nth_difference(values: list[float], order: int = 1) -> list[float | None]:
    data = _values(values)
    if type(order) is not int or not 1 <= order <= 10:
        raise ValueError('order must be between 1 and 10')
    result: list[float | None] = [None] * min(order, len(data))
    for i in range(order, len(data)):
        value = sum((Decimal((-1) ** j * math.comb(order, j)) * data[i - j] for j in range(order + 1)), _ZERO)
        result.append(_out(value))
    return result


@_decimal
def percent_change(values: list[float], periods: int = 1) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data), minimum=1)
    return [None] * k + [None if data[i - k] == 0 else _out(100 * (data[i] - data[i - k]) / data[i - k]) for i in range(k, len(data))]


@_decimal
def log_returns(values: list[float], periods: int = 1) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data), minimum=1)
    result: list[float | None] = [None] * k
    # Input values are floats or exactly representable integers, so 80 digits
    # suffice for their significant digits while keeping logarithms practical.
    with localcontext() as ctx:
        ctx.prec = 80
        for i in range(k, len(data)):
            result.append(None if data[i] <= 0 or data[i - k] <= 0 else _out((data[i] / data[i - k]).ln()))
    return result


@_decimal
def cumulative_sum(values: list[float]) -> list[float | None]:
    data = _values(values)
    result, total = [], _ZERO
    for value in data:
        total += value
        result.append(_out(total))
    return result


@_decimal
def cumulative_product(values: list[float]) -> list[float | None]:
    data = _values(values)
    result, total = [], _ONE
    for value in data:
        total *= value
        result.append(_out(total))
    return result


@_decimal
def expanding_mean(values: list[float]) -> list[float | None]:
    data = _values(values)
    result, total = [], _ZERO
    for i, value in enumerate(data, 1):
        total += value
        result.append(_out(total / i))
    return result


def _rolling(values: list[float], window: int, fn: Callable[[list[Decimal]], Decimal | None]) -> list[float | None]:
    data = _values(values)
    size = _window(window, len(data))
    return [None] * (size - 1) + [_out(fn(data[i - size + 1:i + 1])) for i in range(size - 1, len(data))]


@_decimal
def rolling_sum(values: list[float], window: int) -> list[float | None]:
    return _rolling(values, window, lambda row: sum(row, _ZERO))


@_decimal
def rolling_mean(values: list[float], window: int) -> list[float | None]:
    return _rolling(values, window, _mean)


@_decimal
def rolling_variance(values: list[float], window: int, *, ddof: int = 0) -> list[float | None]:
    df = _ddof(ddof)
    return _rolling(values, window, lambda row: _variance(row, df))


@_decimal
def rolling_std(values: list[float], window: int, *, ddof: int = 0) -> list[float | None]:
    df = _ddof(ddof)
    def compute(row: list[Decimal]) -> Decimal | None:
        value = _variance(row, df)
        return None if value is None else value.sqrt()
    return _rolling(values, window, compute)


@_decimal
def rolling_min(values: list[float], window: int) -> list[float | None]:
    return _rolling(values, window, min)


@_decimal
def rolling_max(values: list[float], window: int) -> list[float | None]:
    return _rolling(values, window, max)


@_decimal
def rolling_median(values: list[float], window: int) -> list[float | None]:
    return _rolling(values, window, lambda row: _quantile(row, Decimal('.5')))


@_decimal
def rolling_quantile(values: list[float], window: int, probability: float) -> list[float | None]:
    q = _number(probability)
    if not 0 <= q <= 1:
        raise ValueError('probability must be in [0, 1]')
    return _rolling(values, window, lambda row: _quantile(row, q))


@_decimal
def exponential_moving_average(values: list[float], alpha: float) -> list[float | None]:
    data, a = _values(values), _number(alpha)
    if not 0 < a <= 1:
        raise ValueError('alpha must be in (0, 1]')
    mean = data[0]
    result = [_out(mean)]
    for value in data[1:]:
        mean = a * value + (1 - a) * mean
        result.append(_out(mean))
    return result


def _autocovariance(data: list[Decimal], lag: int, adjusted: bool) -> Decimal:
    mean = _mean(data)
    total = sum(((data[i] - mean) * (data[i + lag] - mean) for i in range(len(data) - lag)), _ZERO)
    return total / (len(data) - lag if adjusted else len(data))


@_decimal
def autocovariance(values: list[float], lag: int = 0, *, adjusted: bool = False) -> float | None:
    data = _values(values)
    k = _shift(lag, len(data) - 1)
    if type(adjusted) is not bool:
        raise ValueError('adjusted must be boolean')
    return _out(_autocovariance(data, k, adjusted))


@_decimal
def autocorrelation(values: list[float], lag: int = 0, *, adjusted: bool = False) -> float | None:
    data = _values(values)
    k = _shift(lag, len(data) - 1)
    if type(adjusted) is not bool:
        raise ValueError('adjusted must be boolean')
    variance = _autocovariance(data, 0, adjusted)
    return None if not variance else _out(_autocovariance(data, k, adjusted) / variance)


@_decimal
def cross_correlation(left: list[float], right: list[float], lag: int = 0) -> float | None:
    """Pearson correlation of left[t] and right[t + lag]."""
    x, y = _values(left), _values(right)
    if len(x) != len(y):
        raise ValueError('series lengths must match')
    k = _shift(lag, len(x) - 1)
    x, y = x[:len(x) - k], y[k:]
    if len(x) < 2:
        return None
    mx, my = _mean(x), _mean(y)
    sx = sum(((v - mx) ** 2 for v in x), _ZERO)
    sy = sum(((v - my) ** 2 for v in y), _ZERO)
    if not sx or not sy:
        return None
    value = sum(((a - mx) * (b - my) for a, b in zip(x, y)), _ZERO) / (sx * sy).sqrt()
    return _out(max(-_ONE, min(_ONE, value)))


@_decimal
def zscore(values: list[float], *, ddof: int = 0) -> list[float | None]:
    data = _values(values)
    var = _variance(data, _ddof(ddof))
    if var is None or not var:
        return [None] * len(data)
    mean, sd = _mean(data), var.sqrt()
    return [_out((x - mean) / sd) for x in data]


@_decimal
def minmax_scale(values: list[float]) -> list[float | None]:
    data = _values(values)
    low, high = min(data), max(data)
    if low == high:
        return [None] * len(data)
    return [_out((x - low) / (high - low)) for x in data]


def _trend(data: list[Decimal]) -> tuple[Decimal, Decimal]:
    if len(data) < 2:
        raise ValueError('at least two values are required')
    center = Decimal(len(data) - 1) / 2
    mean = _mean(data)
    denom = sum(((Decimal(i) - center) ** 2 for i in range(len(data))), _ZERO)
    slope = sum(((Decimal(i) - center) * (value - mean) for i, value in enumerate(data)), _ZERO) / denom
    return mean - slope * center, slope


@_decimal
def linear_trend(values: list[float]) -> dict[str, float | None]:
    intercept, slope = _trend(_values(values))
    return {'intercept': _out(intercept), 'slope': _out(slope)}


@_decimal
def detrend_linear(values: list[float]) -> list[float | None]:
    data = _values(values)
    intercept, slope = _trend(data)
    return [_out(value - intercept - slope * i) for i, value in enumerate(data)]
