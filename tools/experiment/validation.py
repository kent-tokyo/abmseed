"""Shared validation for untrusted experiment values."""

import math


def finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def canonical_u64(value, *, invalid, noncanonical, out_of_range):
    """Return a canonical u64 string while preserving caller-specific errors."""
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError(noncanonical)
    else:
        raise ValueError(invalid)
    if not 0 <= number < 2**64:
        raise ValueError(out_of_range)
    return str(number)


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


def root_mean_square(values):
    """RMS with scaling so tiny representable values do not square to zero."""
    if not values:
        return None
    scale = max(abs(value) for value in values)
    if not scale:
        return 0.0
    return scale * math.sqrt(math.fsum((value / scale) ** 2 for value in values) / len(values))


def schelling_dimensions(width, height, steps):
    """Validate types and the native Schelling grid and tick limits."""
    if (type(width) is not int or type(height) is not int or width < 3 or height < 3
            or width * height > 4_194_304):
        raise ValueError('invalid grid dimensions')
    if type(steps) is not int or not 0 <= steps <= 2**32 - 1:
        raise ValueError('steps must fit in u32')


def schelling_parameters(parameters):
    if type(parameters) is not dict or set(parameters) != {'density', 'threshold'}:
        raise ValueError('invalid Schelling parameters')
    if any(type(value) is not int or not 0 <= value <= 100 for value in parameters.values()):
        raise ValueError('Schelling percentages must be integers between 0 and 100')


def bootstrap_budget(resamples, samples):
    if type(resamples) is not int or not 1 <= resamples <= 100_000:
        raise ValueError('resamples must be between 1 and 100000')
    if type(samples) is not int or samples < 0 or resamples * samples > 10_000_000:
        raise ValueError('bootstrap exceeds 10000000 sampled values')
