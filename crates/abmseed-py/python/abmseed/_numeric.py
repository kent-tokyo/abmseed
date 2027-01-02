"""Input checks shared by the analysis modules."""

from __future__ import annotations

import math
from typing import Any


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
