"""Descriptive distribution, inequality and poverty measures.

Values are nonnegative individual observations with equal population weight.
Undefined or unrepresentable results are returned as None. The calculations
are the Rust module ``abmseed::inequality``.
"""
from __future__ import annotations

from typing import Any

from . import abmseed as _native
from ._numeric import _float, _floats


def _measure(name: str, values: list[float], *options: float) -> float | None:
    return _native._inequality(name, _floats(values), [_float(option) for option in options])


def _ddof(value: int) -> int:
    if type(value) is not int or value not in (0, 1):
        raise ValueError('ddof must be 0 or 1')
    return value


def total(values: list[float]) -> float | None:
    return _measure('total', values)


def mean(values: list[float]) -> float | None:
    return _measure('mean', values)


def median(values: list[float]) -> float | None:
    return _measure('median', values)


def quantile(values: list[float], probability: float) -> float | None:
    return _measure('quantile', values, probability)


def variance(values: list[float], *, ddof: int = 0) -> float | None:
    return _measure('variance', values, _ddof(ddof))


def standard_deviation(values: list[float], *, ddof: int = 0) -> float | None:
    return _measure('standard_deviation', values, _ddof(ddof))


def coefficient_of_variation(values: list[float]) -> float | None:
    return _measure('coefficient_of_variation', values)


def zero_fraction(values: list[float]) -> float | None:
    return _measure('zero_fraction', values)


def lorenz_curve(values: list[float]) -> list[tuple[float | None, float | None]] | None:
    return _native._lorenz_curve(_floats(values))


def generalized_lorenz_curve(values: list[float]) -> list[tuple[float | None, float | None]]:
    return _native._generalized_lorenz_curve(_floats(values))


def gini(values: list[float]) -> float | None:
    return _measure('gini', values)


def hoover(values: list[float]) -> float | None:
    return _measure('hoover', values)


def relative_mean_deviation(values: list[float]) -> float | None:
    return _measure('relative_mean_deviation', values)


def theil_t(values: list[float]) -> float | None:
    return _measure('theil_t', values)


def mean_log_deviation(values: list[float]) -> float | None:
    return _measure('mean_log_deviation', values)


def generalized_entropy(values: list[float], alpha: float) -> float | None:
    return _measure('generalized_entropy', values, alpha)


def atkinson(values: list[float], epsilon: float) -> float | None:
    return _measure('atkinson', values, epsilon)


def bottom_share(values: list[float], fraction: float) -> float | None:
    return _measure('bottom_share', values, fraction)


def top_share(values: list[float], fraction: float) -> float | None:
    return _measure('top_share', values, fraction)


def palma_ratio(values: list[float]) -> float | None:
    return _measure('palma_ratio', values)


def percentile_ratio(values: list[float], lower: float = .1, upper: float = .9) -> float | None:
    return _measure('percentile_ratio', values, lower, upper)


def income_range(values: list[float]) -> float | None:
    return _measure('income_range', values)


def interquantile_range(values: list[float], lower: float = .25, upper: float = .75) -> float | None:
    return _measure('interquantile_range', values, lower, upper)


def poverty_count(values: list[float], line: float) -> int:
    return _native._poverty_count(_floats(values), _float(line))


def poverty_headcount(values: list[float], line: float) -> float | None:
    return _measure('fgt_index', values, line, 0)


def poverty_gap(values: list[float], line: float) -> float | None:
    return _measure('fgt_index', values, line, 1)


def poverty_gap_squared(values: list[float], line: float) -> float | None:
    return _measure('fgt_index', values, line, 2)


def fgt_index(values: list[float], line: float, alpha: float) -> float | None:
    return _measure('fgt_index', values, line, alpha)


def watts_poverty(values: list[float], line: float) -> float | None:
    return _measure('watts_poverty', values, line)


def theil_decomposition(values: list[float], groups: list[str]) -> dict[str, Any] | None:
    data = _floats(values)
    if not isinstance(groups, list) or len(groups) != len(data) or any(type(g) is not str or not 1 <= len(g) <= 128 for g in groups):
        raise ValueError('one nonempty group label per value is required')
    if len(set(groups)) > 100:
        raise ValueError('at most 100 groups are supported')
    result = _native._theil_decomposition(data, groups)
    if result is None:
        return None
    total, within, between, rows = result
    keys = ('group', 'count', 'share', 'mean', 'theil', 'within')
    return {'total': total, 'within': within, 'between': between,
            'groups': [dict(zip(keys, row)) for row in rows]}
