"""Diversity and compositional dissimilarity for nonnegative abundances.

Category positions must be aligned when comparing two vectors. These are
summary statistics, not tests of significance or evidence of causality.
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


def _number(value: Any) -> Decimal:
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError('abundances must be finite numbers')
    result = Decimal(str(value))
    if result < 0 or result > _LIMIT:
        raise ValueError('abundances must be nonnegative and at most 1e100')
    return result


def _values(values: list[float]) -> list[Decimal]:
    if not isinstance(values, list) or not 1 <= len(values) <= _MAX_VALUES:
        raise ValueError('expected 1 to 10000 abundances')
    return [_number(value) for value in values]


def _integer_values(values: list[int]) -> list[Decimal]:
    data = _values(values)
    if any(v != v.to_integral_value() for v in data) or sum(data, _ZERO) > 10**12:
        raise ValueError('estimator requires integer counts totaling at most 1e12')
    return data


def _pair(left: list[float], right: list[float]) -> tuple[list[Decimal], list[Decimal]]:
    a, b = _values(left), _values(right)
    if len(a) != len(b):
        raise ValueError('category vectors must have equal lengths')
    return a, b


def _out(value: Decimal | None) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) and (result != 0 or value == 0) else None


def _probs(data: list[Decimal]) -> list[Decimal] | None:
    total = sum(data, _ZERO)
    return None if total == 0 else [value / total for value in data]


def _entropy(probs: list[Decimal]) -> Decimal:
    return -sum((p * p.ln() for p in probs if p > 0), _ZERO)


def _power_sum(probs: list[Decimal], order: Decimal) -> Decimal:
    return sum((p ** order for p in probs if p > 0), _ZERO)


def _order(value: float) -> Decimal:
    q = _number(value)
    if q > 10:
        raise ValueError('order must be in [0, 10]')
    return q


@_decimal
def richness(values: list[float]) -> int:
    return sum(v > 0 for v in _values(values))


@_decimal
def relative_abundances(values: list[float]) -> list[float | None] | None:
    probs = _probs(_values(values))
    return None if probs is None else [_out(p) for p in probs]


@_decimal
def shannon_entropy(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(_entropy(probs))


@_decimal
def shannon_effective(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(_entropy(probs).exp())


@_decimal
def pielou_evenness(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    if probs is None:
        return None
    count = sum(p > 0 for p in probs)
    return None if count < 2 else _out(_entropy(probs) / Decimal(count).ln())


@_decimal
def simpson_concentration(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(sum((p * p for p in probs), _ZERO))


@_decimal
def gini_simpson(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(_ONE - sum((p * p for p in probs), _ZERO))


@_decimal
def inverse_simpson(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(_ONE / sum((p * p for p in probs), _ZERO))


@_decimal
def berger_parker(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(max(probs))


@_decimal
def inverse_berger_parker(values: list[float]) -> float | None:
    probs = _probs(_values(values))
    return None if probs is None else _out(_ONE / max(probs))


@_decimal
def hill_number(values: list[float], order: float) -> float | None:
    probs, q = _probs(_values(values)), _order(order)
    if probs is None:
        return None
    if q == 0:
        return float(sum(p > 0 for p in probs))
    if q == 1:
        return _out(_entropy(probs).exp())
    return _out((_power_sum(probs, q).ln() / (_ONE - q)).exp())


@_decimal
def renyi_entropy(values: list[float], order: float) -> float | None:
    probs, q = _probs(_values(values)), _order(order)
    if probs is None:
        return None
    if q == 1:
        return _out(_entropy(probs))
    return _out(_power_sum(probs, q).ln() / (_ONE - q))


@_decimal
def tsallis_entropy(values: list[float], order: float) -> float | None:
    probs, q = _probs(_values(values)), _order(order)
    if probs is None:
        return None
    if q == 1:
        return _out(_entropy(probs))
    return _out((_ONE - _power_sum(probs, q)) / (q - _ONE))


@_decimal
def margalef_index(values: list[int]) -> float | None:
    data = _integer_values(values)
    total = sum(data, _ZERO)
    return None if total <= 1 else _out(Decimal(sum(v > 0 for v in data) - 1) / total.ln())


@_decimal
def menhinick_index(values: list[int]) -> float | None:
    data = _integer_values(values)
    total = sum(data, _ZERO)
    return None if total == 0 else _out(Decimal(sum(v > 0 for v in data)) / total.sqrt())


@_decimal
def unbiased_gini_simpson(values: list[int]) -> float | None:
    data = _integer_values(values)
    total = sum(data, _ZERO)
    if total < 2:
        return None
    return _out(_ONE - sum((v * (v - 1) for v in data), _ZERO) / (total * (total - 1)))


@_decimal
def miller_madow_entropy(values: list[int]) -> float | None:
    data = _integer_values(values)
    total = sum(data, _ZERO)
    probs = _probs(data)
    return None if probs is None else _out(_entropy(probs) + Decimal(sum(v > 0 for v in data) - 1) / (2 * total))


@_decimal
def chao1(values: list[int]) -> float | None:
    data = _integer_values(values)
    if sum(data, _ZERO) == 0:
        return None
    observed = sum(v > 0 for v in data)
    singletons = sum(v == 1 for v in data)
    doubletons = sum(v == 2 for v in data)
    extra = Decimal(singletons * singletons) / (2 * doubletons) if doubletons else Decimal(singletons * (singletons - 1)) / 2
    return _out(Decimal(observed) + extra)


@_decimal
def shared_richness(left: list[float], right: list[float]) -> int:
    a, b = _pair(left, right)
    return sum(x > 0 and y > 0 for x, y in zip(a, b))


@_decimal
def jaccard_similarity(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    union = sum(x > 0 or y > 0 for x, y in zip(a, b))
    return None if not union else _out(Decimal(sum(x > 0 and y > 0 for x, y in zip(a, b))) / union)


@_decimal
def sorensen_similarity(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    total = sum(x > 0 for x in a) + sum(y > 0 for y in b)
    return None if not total else _out(Decimal(2 * sum(x > 0 and y > 0 for x, y in zip(a, b))) / total)


@_decimal
def bray_curtis(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    total = sum(a, _ZERO) + sum(b, _ZERO)
    return None if not total else _out(sum((abs(x - y) for x, y in zip(a, b)), _ZERO) / total)


@_decimal
def hellinger_distance(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    p, q = _probs(a), _probs(b)
    if p is None or q is None:
        return None
    return _out((sum(((x.sqrt() - y.sqrt()) ** 2 for x, y in zip(p, q)), _ZERO) / 2).sqrt())


def _js(left: list[Decimal], right: list[Decimal]) -> Decimal | None:
    p, q = _probs(left), _probs(right)
    if p is None or q is None:
        return None
    middle = [(x + y) / 2 for x, y in zip(p, q)]
    divergence = sum((x * (x / m).ln() for x, m in zip(p, middle) if x), _ZERO)
    divergence += sum((y * (y / m).ln() for y, m in zip(q, middle) if y), _ZERO)
    return max(_ZERO, divergence / 2)


@_decimal
def jensen_shannon_divergence(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    return _out(_js(a, b))


@_decimal
def jensen_shannon_distance(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    value = _js(a, b)
    return None if value is None else _out(value.sqrt())


@_decimal
def kullback_leibler(left: list[float], right: list[float]) -> float | None:
    """Directional KL(left || right); infinite values are returned as None."""
    a, b = _pair(left, right)
    p, q = _probs(a), _probs(b)
    if p is None or q is None or any(x > 0 and y == 0 for x, y in zip(p, q)):
        return None
    return _out(max(_ZERO, sum((x * (x / y).ln() for x, y in zip(p, q) if x), _ZERO)))


@_decimal
def overlap_coefficient(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    p, q = _probs(a), _probs(b)
    return None if p is None or q is None else _out(sum((min(x, y) for x, y in zip(p, q)), _ZERO))


@_decimal
def cosine_similarity(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    aa = sum((x * x for x in a), _ZERO)
    bb = sum((x * x for x in b), _ZERO)
    if not aa or not bb:
        return None
    return _out(min(_ONE, sum((x * y for x, y in zip(a, b)), _ZERO) / (aa * bb).sqrt()))


@_decimal
def aitchison_distance(left: list[float], right: list[float]) -> float | None:
    a, b = _pair(left, right)
    if any(v <= 0 for v in a + b):
        raise ValueError('Aitchison distance requires strictly positive abundances')
    log_ratios = [(x / y).ln() for x, y in zip(a, b)]
    center = sum(log_ratios, _ZERO) / len(log_ratios)
    return _out(sum(((value - center) ** 2 for value in log_ratios), _ZERO).sqrt())
