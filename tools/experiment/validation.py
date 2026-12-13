"""Shared validation for untrusted experiment values."""

import math


def finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def canonical_seeds(seeds, *, unique=False):
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be a nonempty array")
    for value in seeds:
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
            raise ValueError("seed must be canonical u64 text")
        number = int(value)
        if not 0 <= number < 2**64 or str(number) != value:
            raise ValueError("seed must be canonical u64 text")
    if unique and len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be distinct")
    return seeds
