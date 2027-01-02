"""Input checks and Decimal helpers shared by the statistics modules."""

from __future__ import annotations

from decimal import Decimal, localcontext
from functools import wraps
import math
from typing import Any, Callable


def _decimal(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def call(*args: Any, **kwargs: Any) -> Any:
        with localcontext() as ctx:
            ctx.prec = 450
            ctx.Emax = 5_000_000
            ctx.Emin = -5_000_000
            return fn(*args, **kwargs)
    return call


def _out(value: Decimal | None) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) and (result != 0 or value == 0) else None


def _float(value: Any) -> float:
    """Accept a finite int or float, but not a bool or a numeric string."""
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is int:
        try:
            return float(value)
        except OverflowError:
            pass
    raise ValueError('expected a finite number')


def _floats(values: Any) -> list[float]:
    if not isinstance(values, list) or not 1 <= len(values) <= 10_000:
        raise ValueError('expected a list of 1 to 10000 numbers')
    return [_float(value) for value in values]
