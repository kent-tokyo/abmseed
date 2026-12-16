"""Diagnostics and reproducible resampling for weighted scalar samples.

See ``docs/weighted-samples.md`` for definitions and statistical assumptions.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
import math
import random
from typing import Sequence

_LIMIT = 100_000


def _finite(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{name} must be a finite number')
    try:
        value = float(value)
    except OverflowError:
        raise ValueError(f'{name} must be a finite number') from None
    if not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    return value


def _probability(value: float) -> float:
    p = _finite(value, 'probability')
    if not 0 <= p <= 1:
        raise ValueError('probability must be between zero and one')
    return p


class WeightedSample:
    """An immutable snapshot of finite scalar values and nonnegative weights.

    Zero-weight observations remain addressable but cannot be selected. Every
    returned collection is a copy. The input is bounded at 100,000 observations.
    """

    def __init__(self, values: Sequence[float], weights: Sequence[float]) -> None:
        if not 0 < len(values) <= _LIMIT or len(values) != len(weights):
            raise ValueError('values and weights must have equal nonzero length at most 100000')
        self._values = tuple(_finite(v, 'value') for v in values)
        raw = tuple(_finite(w, 'weight') for w in weights)
        if any(w < 0 for w in raw):
            raise ValueError('weights must be nonnegative')
        largest = max(raw)
        if largest == 0:
            raise ValueError('at least one weight must be positive')
        scaled = tuple(w / largest for w in raw)
        total = math.fsum(scaled)
        self._weights = tuple(w / total for w in scaled)
        self._order = tuple(sorted(range(len(values)), key=lambda i: self._values[i]))
        self._positive = tuple(i for i in self._order if self._weights[i] > 0)
        self._sorted_values = tuple(self._values[i] for i in self._positive)
        cumulative = []
        running = 0.0
        for i in self._positive:
            running += self._weights[i]
            cumulative.append(min(1.0, running))
        cumulative[-1] = 1.0
        self._sorted_cumulative = tuple(cumulative)
        cumulative = []
        running = 0.0
        last_positive = max(i for i, w in enumerate(self._weights) if w > 0)
        for i, w in enumerate(self._weights):
            running += w
            cumulative.append(1.0 if i >= last_positive else min(1.0, running))
        self._cumulative = tuple(cumulative)

    @classmethod
    def from_log_weights(cls, values: Sequence[float], log_weights: Sequence[float]) -> WeightedSample:
        """Construct from log weights; negative infinity represents zero."""
        if not 0 < len(values) <= _LIMIT or len(values) != len(log_weights):
            raise ValueError('values and weights must have equal nonzero length at most 100000')
        logs = []
        for item in log_weights:
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise ValueError('log weights must be finite or negative infinity')
            try:
                x = float(item)
            except OverflowError:
                raise ValueError('log weights must be finite or negative infinity') from None
            if math.isnan(x) or x == math.inf:
                raise ValueError('log weights must be finite or negative infinity')
            logs.append(x)
        largest = max(logs)
        if largest == -math.inf:
            raise ValueError('at least one log weight must be finite')
        return cls(values, [math.exp(x - largest) for x in logs])

    def count(self) -> int:
        return len(self._values)

    def support_size(self) -> int:
        return len(self._positive)

    def values(self) -> list[float]:
        return list(self._values)

    def normalized_weights(self) -> list[float]:
        return list(self._weights)

    def effective_sample_size(self) -> float:
        return 1.0 / math.fsum(w * w for w in self._weights)

    def relative_effective_sample_size(self) -> float:
        return self.effective_sample_size() / self.count()

    def weight_entropy(self) -> float:
        return -math.fsum(w * math.log(w) for w in self._weights if w > 0)

    def weight_perplexity(self) -> float:
        return math.exp(self.weight_entropy())

    def maximum_weight(self) -> float:
        return max(self._weights)

    def mean(self) -> float:
        return math.fsum(x * w for x, w in zip(self._values, self._weights))

    def variance(self) -> float:
        """Population variance of the discrete weighted distribution."""
        # Subtract an observed anchor first to preserve differences at large offsets.
        anchor = self._values[self._positive[0]]
        differences = [self._values[i] - anchor for i in self._positive]
        if all(math.isfinite(x) for x in differences):
            scale = max(abs(x) for x in differences)
            if scale == 0:
                return 0.0
            scaled = [x / scale for x in differences]
        else:
            scale = max(abs(self._values[i]) for i in self._positive)
            scaled = [self._values[i] / scale for i in self._positive]
        mean_scaled = math.fsum(x * self._weights[i] for x, i in zip(scaled, self._positive))
        variance_scaled = math.fsum(self._weights[i] * (x - mean_scaled) ** 2 for x, i in zip(scaled, self._positive))
        result = (variance_scaled * scale) * scale
        if not math.isfinite(result):
            raise OverflowError('variance exceeds the finite floating-point range')
        return result

    def standard_deviation(self) -> float:
        return math.sqrt(self.variance())

    def corrected_variance(self) -> float | None:
        """Reliability-weight correction; undefined for a single positive weight."""
        prefix = 0.0
        products = []
        for weight in self._weights:
            products.append(weight * prefix)
            prefix += weight
        denominator = 2 * math.fsum(products)
        if denominator <= 0:
            return None
        result = self.variance() / denominator
        if not math.isfinite(result):
            raise OverflowError('corrected variance exceeds the finite floating-point range')
        return result

    def monte_carlo_standard_error(self) -> float:
        """Heuristic sqrt(weighted population variance / weight-based ESS)."""
        return math.sqrt(self.variance() / self.effective_sample_size())

    def cdf(self, value: float) -> float:
        """Weight of observations less than or equal to value."""
        x = _finite(value, 'value')
        index = bisect_right(self._sorted_values, x)
        return self._sorted_cumulative[index - 1] if index else 0.0

    def survival(self, value: float) -> float:
        """Weight of observations strictly greater than value."""
        x = _finite(value, 'value')
        return math.fsum(self._weights[i] for i in self._positive if self._values[i] > x)

    def probability_between(self, lower: float, upper: float) -> float:
        """Weight of observations in the closed interval [lower, upper]."""
        lo, hi = _finite(lower, 'lower'), _finite(upper, 'upper')
        if lo > hi:
            raise ValueError('lower must not exceed upper')
        return math.fsum(self._weights[i] for i in self._positive if lo <= self._values[i] <= hi)

    def quantile(self, probability: float) -> float:
        """Inverse empirical CDF, including the minimum at probability zero."""
        p = _probability(probability)
        if p == 0:
            return self._sorted_values[0]
        if p == 1:
            return self._sorted_values[-1]
        index = min(bisect_left(self._sorted_cumulative, p), len(self._positive) - 1)
        return self._sorted_values[index]

    def median(self) -> float:
        return self.quantile(.5)

    def equal_tailed_interval(self, level: float = .95) -> tuple[float, float]:
        level = _probability(level)
        if level == 0 or level == 1:
            raise ValueError('level must be strictly between zero and one')
        tail = (1 - level) / 2
        return self.quantile(tail), self.quantile(1 - tail)

    def multinomial_indices(self, size: int, seed: int) -> list[int]:
        """Independent draws, returned as original observation indices."""
        n, rng = self._rng(size, seed)
        return [self._index(rng.random()) for _ in range(n)]

    def systematic_indices(self, size: int, seed: int) -> list[int]:
        """One random offset and equally spaced positions."""
        n, rng = self._rng(size, seed)
        if n == 0:
            return []
        offset = rng.random()
        return [self._index(min((i + offset) / n, math.nextafter(1.0, 0.0))) for i in range(n)]

    def stratified_indices(self, size: int, seed: int) -> list[int]:
        """One independent random position per equal-width stratum."""
        n, rng = self._rng(size, seed)
        if n == 0:
            return []
        return [self._index(min((i + rng.random()) / n, math.nextafter(1.0, 0.0))) for i in range(n)]

    def residual_indices(self, size: int, seed: int) -> list[int]:
        """Deterministic floor allocation plus multinomial residual draws."""
        n, rng = self._rng(size, seed)
        floors = [int(n * w) for w in self._weights]
        remaining = n - sum(floors)
        result = [i for i, count in enumerate(floors) for _ in range(count)]
        if remaining:
            residual = [max(0.0, n * w - count) for w, count in zip(self._weights, floors)]
            total = math.fsum(residual)
            cumulative = []
            running = 0.0
            for w in residual:
                running += w / total
                cumulative.append(running)
            cumulative[-1] = 1.0
            result.extend(bisect_right(cumulative, rng.random()) for _ in range(remaining))
        return result

    def _index(self, position: float) -> int:
        return bisect_right(self._cumulative, position)

    @staticmethod
    def _rng(size: int, seed: int) -> tuple[int, random.Random]:
        if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= _LIMIT:
            raise ValueError('size must be an integer between 0 and 100000')
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**64 - 1:
            raise ValueError('seed must be a u64 integer')
        return size, random.Random(seed)
