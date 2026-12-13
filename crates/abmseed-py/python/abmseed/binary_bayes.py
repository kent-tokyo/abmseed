"""Beta-binomial inference for exchangeable binary experiment outcomes.

See ``docs/binary-bayes.md`` for assumptions and numerical limits.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

_MAX_TOTAL = 100_000
_MAX_PREDICTIONS = 1_000


def _count(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > _MAX_TOTAL:
        raise ValueError(f'{name} must be a nonnegative integer at most 100000')
    return value


def _unit(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1 or not math.isfinite(value):
        raise ValueError(f'{name} must be finite and between zero and one')
    return float(value)


def _log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _beta_fraction(a: float, b: float, x: float) -> float:
    # Modified Lentz iteration for the incomplete beta continued fraction.
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 10001):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) <= 3e-14:
            return h
    raise ArithmeticError('incomplete beta calculation did not converge')


def _beta_lower(a: float, b: float, x: float) -> float:
    if x == 0:
        return 0.0
    if x == 1:
        return 1.0
    log_front = a * math.log(x) + b * math.log1p(-x) - _log_beta(a, b)
    front = math.exp(log_front)
    if x < (a + 1) / (a + b + 2):
        return min(1.0, max(0.0, front * _beta_fraction(a, b, x) / a))
    return min(1.0, max(0.0, 1 - front * _beta_fraction(b, a, 1 - x) / b))


@dataclass(frozen=True)
class BinaryPosterior:
    """Immutable beta prior and Bernoulli observation counts.

    Observations are assumed conditionally independent with a shared success
    probability. Updates return a new object and never alter this instance.
    """
    prior_alpha: float = 1.0
    prior_beta: float = 1.0
    successes: int = 0
    failures: int = 0

    def __post_init__(self) -> None:
        for value in (self.prior_alpha, self.prior_beta):
            if isinstance(value, bool) or not isinstance(value, (float, int)) or not 1e-6 <= value <= _MAX_TOTAL or not math.isfinite(value):
                raise ValueError('prior parameters must be finite and between 1e-6 and 100000')
        _count(self.successes, 'successes')
        _count(self.failures, 'failures')
        if self.prior_alpha + self.prior_beta + self.successes + self.failures > _MAX_TOTAL:
            raise ValueError('posterior parameter sum exceeds 100000')

    @property
    def alpha(self) -> float:
        return self.prior_alpha + self.successes

    @property
    def beta(self) -> float:
        return self.prior_beta + self.failures

    @property
    def observations(self) -> int:
        return self.successes + self.failures

    def update(self, successes: int, failures: int) -> BinaryPosterior:
        _count(successes, 'successes')
        _count(failures, 'failures')
        return BinaryPosterior(self.prior_alpha, self.prior_beta, self.successes + successes, self.failures + failures)

    def update_outcomes(self, outcomes: Sequence[bool]) -> BinaryPosterior:
        if len(outcomes) > _MAX_TOTAL:
            raise ValueError('too many outcomes')
        if any(type(x) is not bool for x in outcomes):
            raise ValueError('outcomes must contain only booleans')
        successes = sum(outcomes)
        return self.update(successes, len(outcomes) - successes)

    def combine(self, other: BinaryPosterior) -> BinaryPosterior:
        """Pool disjoint observations under the same prior, counted once."""
        if not isinstance(other, BinaryPosterior) or (self.prior_alpha, self.prior_beta) != (other.prior_alpha, other.prior_beta):
            raise ValueError('posteriors must have the same prior')
        return self.update(other.successes, other.failures)

    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    def variance(self) -> float:
        s = self.alpha + self.beta
        return self.alpha * self.beta / (s * s * (s + 1))

    def standard_deviation(self) -> float:
        return math.sqrt(self.variance())

    def mode(self) -> float | None:
        a, b = self.alpha, self.beta
        if a > 1 and b > 1:
            return (a - 1) / (a + b - 2)
        if a <= 1 and b >= 1 and (a, b) != (1, 1):
            return 0.0
        if b <= 1 and a >= 1 and (a, b) != (1, 1):
            return 1.0
        return None

    def log_density(self, probability: float) -> float:
        x = _unit(probability, 'probability')
        a, b = self.alpha, self.beta
        if x == 0:
            return math.inf if a < 1 else -math.inf if a > 1 else -_log_beta(a, b)
        if x == 1:
            return math.inf if b < 1 else -math.inf if b > 1 else -_log_beta(a, b)
        return (a - 1) * math.log(x) + (b - 1) * math.log1p(-x) - _log_beta(a, b)

    def density(self, probability: float) -> float:
        value = self.log_density(probability)
        try:
            return math.exp(value)
        except OverflowError:
            return math.inf

    def cdf(self, probability: float) -> float:
        return _beta_lower(self.alpha, self.beta, _unit(probability, 'probability'))

    def survival(self, probability: float) -> float:
        x = _unit(probability, 'probability')
        return _beta_lower(self.beta, self.alpha, 1 - x)

    def quantile(self, probability: float) -> float:
        p = _unit(probability, 'probability')
        if p == 0 or p == 1:
            return p
        lo, hi = 0.0, 1.0
        for _ in range(1100):
            mid = lo + (hi - lo) / 2
            if mid == lo or mid == hi:
                break
            if self.cdf(mid) < p:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def credible_interval(self, level: float = .95) -> tuple[float, float]:
        level = _unit(level, 'level')
        if level == 0 or level == 1:
            raise ValueError('level must be strictly between zero and one')
        tail = (1 - level) / 2
        return self.quantile(tail), self.quantile(1 - tail)

    def probability_above(self, threshold: float) -> float:
        return self.survival(threshold)

    def probability_between(self, lower: float, upper: float) -> float:
        lo, hi = _unit(lower, 'lower'), _unit(upper, 'upper')
        if lo > hi:
            raise ValueError('lower must not exceed upper')
        # Subtract the smaller tail to reduce cancellation near one.
        if lo > self.mean():
            return max(0.0, self.survival(lo) - self.survival(hi))
        return max(0.0, self.cdf(hi) - self.cdf(lo))

    def log_sequence_evidence(self) -> float:
        """Log marginal probability of this particular ordered binary sequence."""
        return _log_beta(self.alpha, self.beta) - _log_beta(self.prior_alpha, self.prior_beta)

    def log_count_evidence(self) -> float:
        """Log marginal probability of observing the count in any order."""
        n = self.observations
        return math.lgamma(n + 1) - math.lgamma(self.successes + 1) - math.lgamma(self.failures + 1) + self.log_sequence_evidence()

    def predictive_mean(self, trials: int) -> float:
        return self._trials(trials) * self.mean()

    def predictive_variance(self, trials: int) -> float:
        n = self._trials(trials)
        s = self.alpha + self.beta
        return n * self.alpha * self.beta * (s + n) / (s * s * (s + 1))

    def predictive_standard_deviation(self, trials: int) -> float:
        return math.sqrt(self.predictive_variance(trials))

    def predictive_log_pmf(self, successes: int, trials: int) -> float:
        n = self._trials(trials)
        k = _count(successes, 'successes')
        if k > n:
            return -math.inf
        return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
                + _log_beta(self.alpha + k, self.beta + n - k) - _log_beta(self.alpha, self.beta))

    def predictive_pmf(self, successes: int, trials: int) -> float:
        return math.exp(self.predictive_log_pmf(successes, trials))

    def predictive_cdf(self, successes: int, trials: int) -> float:
        n = self._trials(trials)
        k = _count(successes, 'successes')
        if k >= n:
            return 1.0
        return min(1.0, math.fsum(self.predictive_pmf(i, n) for i in range(k + 1)))

    def predictive_survival(self, successes: int, trials: int) -> float:
        n = self._trials(trials)
        k = _count(successes, 'successes')
        if k >= n:
            return 0.0
        return min(1.0, math.fsum(self.predictive_pmf(i, n) for i in range(k + 1, n + 1)))

    def predictive_quantile(self, probability: float, trials: int) -> int:
        p = _unit(probability, 'probability')
        n = self._trials(trials)
        if p == 0:
            return 0
        if p == 1:
            return n
        total = 0.0
        for k in range(n + 1):
            total += self.predictive_pmf(k, n)
            if total >= p:
                return k
        return n

    def predictive_interval(self, trials: int, level: float = .95) -> tuple[int, int]:
        level = _unit(level, 'level')
        if level == 0 or level == 1:
            raise ValueError('level must be strictly between zero and one')
        tail = (1 - level) / 2
        return self.predictive_quantile(tail, trials), self.predictive_quantile(1 - tail, trials)

    @staticmethod
    def _trials(trials: int) -> int:
        n = _count(trials, 'trials')
        if n > _MAX_PREDICTIONS:
            raise ValueError('at most 1000 predictive trials are supported')
        return n
