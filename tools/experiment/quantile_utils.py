"""Quantiles over nonempty, already sorted samples."""

import math


def linear_quantile(values, probability):
    """Interpolate linearly at probability * (n - 1)."""
    position = (len(values) - 1) * probability
    lower, upper = math.floor(position), math.ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def nearest_rank(values, probability):
    """Select the bounded one-based nearest rank."""
    return values[max(0, min(len(values) - 1, math.ceil(probability * len(values)) - 1))]
