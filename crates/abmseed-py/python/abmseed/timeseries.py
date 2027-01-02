"""Descriptive time-series helpers for regularly sampled numeric observations.

Inputs contain finite values only; undefined or unrepresentable outputs are
None. The calculations are the Rust module ``abmseed::timeseries``.
"""
from __future__ import annotations

from typing import Any

from . import abmseed as _native
from ._numeric import _float, _floats

_MAX_WORK = 1_000_000


def _number(value: Any) -> float:
    result = _float(value)
    if result != value:
        raise ValueError('integer is not exactly representable as a float')
    if abs(result) > 1e100:
        raise ValueError('value magnitude exceeds 1e100')
    return result


def _values(values: list[float]) -> list[float]:
    data = _floats(values)
    if data != values:
        raise ValueError('integer is not exactly representable as a float')
    return data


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


def _adjusted(value: bool) -> bool:
    if type(value) is not bool:
        raise ValueError('adjusted must be boolean')
    return value


def _rolling(name: str, values: list[float], window: int, *ddof: int) -> list[float | None]:
    data = _values(values)
    return _native._timeseries(name, data, [_window(window, len(data)), *ddof])


def lag(values: list[float], periods: int = 1, *, fill: float | None = None) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data))
    replacement = None if fill is None else _number(fill)
    return [replacement] * k + data[:len(data) - k]


def lead(values: list[float], periods: int = 1, *, fill: float | None = None) -> list[float | None]:
    data = _values(values)
    k = _shift(periods, len(data))
    replacement = None if fill is None else _number(fill)
    return data[k:] + [replacement] * k


def difference(values: list[float], periods: int = 1) -> list[float | None]:
    data = _values(values)
    return _native._timeseries('difference', data, [_shift(periods, len(data), minimum=1)])


def nth_difference(values: list[float], order: int = 1) -> list[float | None]:
    data = _values(values)
    if type(order) is not int or not 1 <= order <= 10:
        raise ValueError('order must be between 1 and 10')
    return _native._timeseries('nth_difference', data, [order])


def percent_change(values: list[float], periods: int = 1) -> list[float | None]:
    data = _values(values)
    return _native._timeseries('percent_change', data, [_shift(periods, len(data), minimum=1)])


def log_returns(values: list[float], periods: int = 1) -> list[float | None]:
    data = _values(values)
    return _native._timeseries('log_returns', data, [_shift(periods, len(data), minimum=1)])


def cumulative_sum(values: list[float]) -> list[float | None]:
    return _native._timeseries('cumulative_sum', _values(values), [])


def cumulative_product(values: list[float]) -> list[float | None]:
    return _native._timeseries('cumulative_product', _values(values), [])


def expanding_mean(values: list[float]) -> list[float | None]:
    return _native._timeseries('expanding_mean', _values(values), [])


def rolling_sum(values: list[float], window: int) -> list[float | None]:
    return _rolling('rolling_sum', values, window)


def rolling_mean(values: list[float], window: int) -> list[float | None]:
    return _rolling('rolling_mean', values, window)


def rolling_variance(values: list[float], window: int, *, ddof: int = 0) -> list[float | None]:
    return _rolling('rolling_variance', values, window, _ddof(ddof))


def rolling_std(values: list[float], window: int, *, ddof: int = 0) -> list[float | None]:
    return _rolling('rolling_std', values, window, _ddof(ddof))


def rolling_min(values: list[float], window: int) -> list[float | None]:
    return _rolling('rolling_min', values, window)


def rolling_max(values: list[float], window: int) -> list[float | None]:
    return _rolling('rolling_max', values, window)


def rolling_median(values: list[float], window: int) -> list[float | None]:
    return _rolling('rolling_median', values, window)


def rolling_quantile(values: list[float], window: int, probability: float) -> list[float | None]:
    data = _values(values)
    return _native._rolling_quantile(data, _window(window, len(data)), _number(probability))


def exponential_moving_average(values: list[float], alpha: float) -> list[float | None]:
    return _native._exponential_moving_average(_values(values), _number(alpha))


def autocovariance(values: list[float], lag: int = 0, *, adjusted: bool = False) -> float | None:
    data = _values(values)
    return _native._autocovariance(data, _shift(lag, len(data) - 1), _adjusted(adjusted))


def autocorrelation(values: list[float], lag: int = 0, *, adjusted: bool = False) -> float | None:
    data = _values(values)
    return _native._autocorrelation(data, _shift(lag, len(data) - 1), _adjusted(adjusted))


def cross_correlation(left: list[float], right: list[float], lag: int = 0) -> float | None:
    """Pearson correlation of left[t] and right[t + lag]."""
    x, y = _values(left), _values(right)
    if len(x) != len(y):
        raise ValueError('series lengths must match')
    return _native._cross_correlation(x, y, _shift(lag, len(x) - 1))


def zscore(values: list[float], *, ddof: int = 0) -> list[float | None]:
    return _native._timeseries('zscore', _values(values), [_ddof(ddof)])


def minmax_scale(values: list[float]) -> list[float | None]:
    return _native._timeseries('minmax_scale', _values(values), [])


def linear_trend(values: list[float]) -> dict[str, float | None]:
    intercept, slope = _native._linear_trend(_values(values))
    return {'intercept': intercept, 'slope': slope}


def detrend_linear(values: list[float]) -> list[float | None]:
    return _native._timeseries('detrend_linear', _values(values), [])
