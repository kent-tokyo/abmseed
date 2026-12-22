"""High-precision Decimal helpers shared by the statistics modules."""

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
