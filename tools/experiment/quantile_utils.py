"""Quantiles over nonempty, already sorted samples."""

import math


def linear_quantile(values, probability):
    """Interpolate linearly at probability * (n - 1)."""
    position = (len(values) - 1) * probability
    lower, upper = math.floor(position), math.ceil(position)
    a, b = values[lower], values[upper]
    fraction = position - lower
    if lower == upper:
        return a
    if a <= 0 <= b:
        return (1.0 - fraction) * a + fraction * b
    return a + (b - a) * fraction


def nearest_rank(values, probability):
    """Select the bounded one-based nearest rank."""
    return values[max(0, min(len(values) - 1, math.ceil(probability * len(values)) - 1))]
