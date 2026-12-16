"""Descriptive effect sizes for independent and paired experiment outcomes.

Differences are always B minus A. Undefined or unrepresentable results are
None; invalid data is rejected and no observations are silently dropped.
"""
from bisect import bisect_left, bisect_right
from decimal import Decimal, localcontext
from functools import wraps
import math

_MAX_SAMPLE = 5000
_MAX_TOTAL = 10_000
_MAX_PAIRS = 100_000
_LIMIT = Decimal('1e100')
_ZERO = Decimal(0)
_ONE = Decimal(1)


def _decimal(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        with localcontext() as ctx:
            ctx.prec = 450
            return fn(*args, **kwargs)
    return call


def _number(value):
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError('values must be finite numbers')
    result = Decimal(str(value))
    if result.copy_abs() > _LIMIT:
        raise ValueError('value magnitude exceeds 1e100')
    return result


def _out(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) and (number != 0 or value == 0) else None


def _sample(values, minimum=1):
    if not isinstance(values, list) or not minimum <= len(values) <= _MAX_SAMPLE:
        raise ValueError('invalid sample size')
    return [_number(x) for x in values]


def _independent(a, b, minimum=1):
    return _sample(a, minimum), _sample(b, minimum)


def _paired(a, b, minimum=1):
    x, y = _independent(a, b, minimum)
    if len(x) != len(y):
        raise ValueError('paired samples must have equal length')
    return x, y


def _mean(values): return sum(values, _ZERO) / len(values)


def _median(values):
    ordered = sorted(values)
    n = len(ordered)
    return (ordered[(n - 1) // 2] + ordered[n // 2]) / 2


def _variance(values):
    if len(values) < 2:
        return None
    mean = _mean(values)
    return sum(((x - mean) ** 2 for x in values), _ZERO) / (len(values) - 1)


def _div(numerator, denominator):
    return None if denominator == 0 else numerator / denominator


def _j(df):
    # Exact normal-theory Hedges correction; df=1 is not supported.
    if df <= 1:
        return None
    return Decimal(str(math.exp(math.lgamma(df / 2) - .5 * math.log(df / 2) - math.lgamma((df - 1) / 2))))


def _pooled(a, b):
    va, vb = _variance(a), _variance(b)
    return (((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2)).sqrt()


def _average_sd(a, b):
    return ((_variance(a) + _variance(b)) / 2).sqrt()


@_decimal
def mean_difference(a, b):
    x, y = _independent(a, b)
    return _out(_mean(y) - _mean(x))


@_decimal
def paired_mean_difference(a, b):
    x, y = _paired(a, b)
    return _out(_mean([v - u for u, v in zip(x, y)]))


@_decimal
def median_difference(a, b):
    x, y = _independent(a, b)
    return _out(_median(y) - _median(x))


@_decimal
def paired_median_difference(a, b):
    x, y = _paired(a, b)
    return _out(_median([v - u for u, v in zip(x, y)]))


@_decimal
def cohens_d(a, b):
    x, y = _independent(a, b, 2)
    return _out(_div(_mean(y) - _mean(x), _pooled(x, y)))


@_decimal
def hedges_g(a, b):
    x, y = _independent(a, b, 2)
    d = _div(_mean(y) - _mean(x), _pooled(x, y))
    return _out(None if d is None else d * _j(len(x) + len(y) - 2))


@_decimal
def glass_delta(a, b):
    """Standardize mean difference by the sample SD of baseline A."""
    x, y = _independent(a, b, 2)
    return _out(_div(_mean(y) - _mean(x), _variance(x).sqrt()))


@_decimal
def unpooled_d(a, b):
    """Standardize by sqrt((variance_A + variance_B) / 2)."""
    x, y = _independent(a, b, 2)
    return _out(_div(_mean(y) - _mean(x), _average_sd(x, y)))


def _paired_z(a, b):
    diffs = [v - u for u, v in zip(a, b)]
    return _div(_mean(diffs), _variance(diffs).sqrt())


@_decimal
def paired_dz(a, b):
    x, y = _paired(a, b, 2)
    return _out(_paired_z(x, y))


@_decimal
def paired_dav(a, b):
    x, y = _paired(a, b, 2)
    return _out(_div(_mean(y) - _mean(x), _average_sd(x, y)))


@_decimal
def paired_drm(a, b):
    """Return dz * sqrt(2*(1-r)), where r is paired Pearson correlation."""
    x, y = _paired(a, b, 2)
    dz = _paired_z(x, y)
    mx, my = _mean(x), _mean(y)
    sx = sum(((v - mx) ** 2 for v in x), _ZERO)
    sy = sum(((v - my) ** 2 for v in y), _ZERO)
    if dz is None or not sx or not sy:
        return None
    correlation = sum(((u - mx) * (v - my) for u, v in zip(x, y)), _ZERO) / (sx * sy).sqrt()
    correlation = max(-_ONE, min(_ONE, correlation))
    if correlation == 1:
        return None
    return _out(dz * (2 * (1 - correlation)).sqrt())


@_decimal
def paired_hedges_gz(a, b):
    x, y = _paired(a, b, 3)
    value = _paired_z(x, y)
    return _out(None if value is None else value * _j(len(x) - 1))


@_decimal
def paired_hedges_gav(a, b):
    x, y = _paired(a, b, 3)
    value = _div(_mean(y) - _mean(x), _average_sd(x, y))
    return _out(None if value is None else value * _j(len(x) - 1))


@_decimal
def trimmed_mean_difference(a, b, fraction=.2):
    x, y = _independent(a, b)
    f = _number(fraction)
    if not 0 <= f < Decimal('.5'):
        raise ValueError('trim fraction must be in [0, 0.5)')
    def trimmed(values):
        n = int(f * len(values))
        ordered = sorted(values)
        return _mean(ordered[n:len(values) - n])
    return _out(trimmed(y) - trimmed(x))


@_decimal
def robust_median_difference(a, b):
    """Median difference divided by 1.4826 times the mean of group MADs."""
    x, y = _independent(a, b)
    mx, my = _median(x), _median(y)
    mad_a = _median([abs(v - mx) for v in x])
    mad_b = _median([abs(v - my) for v in y])
    return _out(_div(my - mx, Decimal('1.4826') * (mad_a + mad_b) / 2))


def _superiority(x, y):
    ordered = sorted(x)
    score = sum((Decimal(bisect_left(ordered, v)) + Decimal(bisect_right(ordered, v) - bisect_left(ordered, v)) / 2 for v in y), _ZERO)
    return score / (len(x) * len(y))


@_decimal
def probability_superiority(a, b):
    """Probability B>A plus half the probability of an exact tie."""
    x, y = _independent(a, b)
    return _out(_superiority(x, y))


@_decimal
def cliffs_delta(a, b):
    x, y = _independent(a, b)
    return _out(2 * _superiority(x, y) - 1)


@_decimal
def paired_probability_superiority(a, b):
    x, y = _paired(a, b)
    wins = sum(v > u for u, v in zip(x, y))
    ties = sum(v == u for u, v in zip(x, y))
    return _out((Decimal(wins) + Decimal(ties) / 2) / len(x))


@_decimal
def signed_rank_biserial(a, b):
    """Paired rank-biserial correlation, dropping zero differences."""
    x, y = _paired(a, b)
    diffs = sorted((abs(v - u), 1 if v > u else -1) for u, v in zip(x, y) if v != u)
    if not diffs:
        return None
    pos = neg = _ZERO
    i = 0
    while i < len(diffs):
        j = i + 1
        while j < len(diffs) and diffs[j][0] == diffs[i][0]:
            j += 1
        rank = Decimal(i + 1 + j) / 2
        pos += rank * sum(sign > 0 for _, sign in diffs[i:j])
        neg += rank * sum(sign < 0 for _, sign in diffs[i:j])
        i = j
    return _out((pos - neg) / (pos + neg))


@_decimal
def ks_distance(a, b):
    """Maximum absolute difference between empirical distribution functions."""
    x, y = _independent(a, b)
    x.sort(); y.sort()
    i = j = 0
    maximum = _ZERO
    while i < len(x) or j < len(y):
        if j == len(y) or (i < len(x) and x[i] <= y[j]):
            value = x[i]
        else:
            value = y[j]
        while i < len(x) and x[i] == value: i += 1
        while j < len(y) and y[j] == value: j += 1
        maximum = max(maximum, abs(Decimal(i) / len(x) - Decimal(j) / len(y)))
    return _out(maximum)


def _anova(groups):
    if not isinstance(groups, list) or not 2 <= len(groups) <= 100:
        raise ValueError('expected 2 to 100 groups')
    clean = [_sample(g) for g in groups]
    n = sum(len(g) for g in clean)
    if n > _MAX_TOTAL:
        raise ValueError('too many observations')
    grand = sum((sum(g, _ZERO) for g in clean), _ZERO) / n
    means = [_mean(g) for g in clean]
    between = sum((len(g) * (mean - grand) ** 2 for g, mean in zip(clean, means)), _ZERO)
    within = sum(((value - mean) ** 2 for g, mean in zip(clean, means) for value in g), _ZERO)
    return n, len(clean), between, within


@_decimal
def eta_squared(groups):
    _, _, between, within = _anova(groups)
    return _out(_div(between, between + within))


@_decimal
def omega_squared(groups):
    """One-way omega squared, truncated to zero if the estimate is negative."""
    n, k, between, within = _anova(groups)
    if n <= k or between + within == 0:
        return None
    mean_within = within / (n - k)
    return _out(max(_ZERO, (between - (k - 1) * mean_within) / (between + within + mean_within)))


@_decimal
def cohens_f(groups):
    _, _, between, within = _anova(groups)
    if between + within == 0 or within == 0:
        return None
    return _out((between / within).sqrt())


@_decimal
def hodges_lehmann_independent(a, b):
    x, y = _independent(a, b)
    if len(x) * len(y) > _MAX_PAIRS:
        raise ValueError('pair budget exceeded')
    return _out(_median([v - u for u in x for v in y]))


@_decimal
def hodges_lehmann_paired(a, b):
    x, y = _paired(a, b)
    n = len(x)
    if n * (n + 1) // 2 > _MAX_PAIRS:
        raise ValueError('pair budget exceeded')
    diffs = [v - u for u, v in zip(x, y)]
    return _out(_median([(diffs[i] + diffs[j]) / 2 for i in range(n) for j in range(i, n)]))


@_decimal
def median_ratio(a, b):
    x, y = _independent(a, b)
    return _out(_div(_median(y), _median(x)))


@_decimal
def geometric_mean_ratio(a, b):
    x, y = _independent(a, b)
    if any(v <= 0 for v in x + y):
        raise ValueError('geometric mean requires positive values')
    difference = math.fsum(math.log(float(v)) for v in y) / len(y) - math.fsum(math.log(float(v)) for v in x) / len(x)
    try:
        result = math.exp(difference)
    except OverflowError:
        return None
    return result if math.isfinite(result) and result != 0 else None


def _quantile(values, q):
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    i = int(position)
    f = position - i
    return ordered[i] if i == len(ordered) - 1 else ordered[i] + f * (ordered[i + 1] - ordered[i])


@_decimal
def quantile_difference(a, b, q):
    x, y = _independent(a, b)
    level = _number(q)
    if not 0 <= level <= 1:
        raise ValueError('quantile must be in [0, 1]')
    return _out(_quantile(y, level) - _quantile(x, level))
