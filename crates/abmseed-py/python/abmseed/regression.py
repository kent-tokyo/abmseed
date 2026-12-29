"""Summarize how parameters moved an outcome across simulation runs.

``rows`` is a list of dictionaries, one per observation, such as
``experiment.DataCollector.model_rows()``, or an :class:`abmseed.table.Table`.
Terms name a column or are built with :func:`square`, :func:`log`,
:func:`dummies` and :func:`interaction`:

* :func:`ols` fits a linear regression, optionally with one intercept per
  group (``fixed_effects="seed"``) and cluster-robust errors.
* :func:`logit` fits a logistic regression to a 0/1 outcome.
* :func:`partial_correlation` measures association with other parameters held
  fixed; ``rank=True`` gives the PRCC used in sensitivity analysis.

The estimators are the Rust ``abmseed-calibration`` crate. Missing values are
errors; no observation or column is dropped silently.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from . import abmseed as _native

__all__ = [
    "Term", "Effect", "Test", "Correlation", "Regression", "square", "log", "dummies",
    "interaction", "ols", "logit", "partial_correlation",
]

_MAX_ROWS = 100_000
_MAX_COLUMNS = 64
_INTERCEPT = "intercept"


@dataclass(frozen=True)
class Term:
    """One or more design columns; build it with the functions of this module."""

    # Each column is a product of factors (variable, kind, level).
    columns: tuple


def _variable(name: Any) -> str:
    if not isinstance(name, str) or not name:
        raise ValueError("variable names must be nonempty strings")
    return name


def _single(name: str, kind: str) -> Term:
    return Term((((_variable(name), kind, None),),))


def square(name: str) -> Term:
    """``name`` squared."""
    return _single(name, "square")


def log(name: str) -> Term:
    """Natural logarithm of ``name``, which must be positive."""
    return _single(name, "log")


@dataclass(frozen=True)
class _Dummies:
    name: str
    base: Any


def dummies(name: str, *, base: Any = None) -> Any:
    """One 0/1 column per level of ``name`` except ``base``.

    Levels may be strings, numbers or booleans. The default base is the
    smallest level.
    """
    return _Dummies(_variable(name), base)


def interaction(first: Any, second: Any) -> Any:
    """Products of the columns of two terms (a coefficient dummy when one is
    :func:`dummies`). Add the terms themselves too to keep their own effects."""
    return _Product(first, second)


@dataclass(frozen=True)
class _Product:
    first: Any
    second: Any


def _records(rows: Any) -> list:
    records = getattr(rows, "records", None)
    rows = records() if callable(records) else rows
    if not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= _MAX_ROWS:
        raise ValueError(f"rows must be 1 to {_MAX_ROWS} observations")
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError("every observation must be a dictionary")
    return list(rows)


def _column(rows: list, name: str) -> list:
    try:
        return [row[name] for row in rows]
    except KeyError:
        raise ValueError(f"missing value of {name!r}") from None


def _numbers(rows: list, name: str) -> list[float]:
    values = _column(rows, name)
    for value in values:
        if not isinstance(value, (int, float)) and not hasattr(value, "__float__"):
            raise ValueError(f"{name!r} must be numeric; use dummies({name!r}) for categories")
    result = [float(value) for value in values]
    if any(not abs(value) <= 1e100 for value in result):
        raise ValueError(f"{name!r} has a value that is not finite or exceeds 1e100")
    return result


def _expand(term: Any, rows: list) -> list:
    if isinstance(term, str):
        return list(_single(term, "linear").columns)
    if isinstance(term, Term):
        return list(term.columns)
    if isinstance(term, _Product):
        columns = [a + b for a in _expand(term.first, rows) for b in _expand(term.second, rows)]
        if len(columns) > _MAX_COLUMNS:
            raise ValueError(f"at most {_MAX_COLUMNS} columns")
        return columns
    if isinstance(term, _Dummies):
        values = _column(rows, term.name)
        if any(not isinstance(v, (str, int, float)) or v != v for v in values):
            raise ValueError(f"levels of {term.name!r} must be strings or numbers")
        try:
            levels = sorted(set(values))
        except TypeError:
            raise ValueError(f"levels of {term.name!r} must have one type") from None
        if not 2 <= len(levels) <= _MAX_COLUMNS + 1:
            raise ValueError(f"{term.name!r} needs 2 to {_MAX_COLUMNS + 1} levels")
        base = levels[0] if term.base is None else term.base
        if base not in levels:
            raise ValueError(f"base {base!r} is not a level of {term.name!r}")
        return [((term.name, "dummy", (level, tuple(levels))),) for level in levels if level != base]
    raise ValueError("terms must be column names or term functions")


def _label(column: tuple) -> str:
    names = {"linear": "{}", "square": "{}^2", "log": "log({})"}
    return ":".join(
        f"{name}[{level[0]}]" if kind == "dummy" else names[kind].format(name)
        for name, kind, level in column)


def _values(column: tuple, rows: list, derivative: str | None = None) -> list[float]:
    """The column, or its derivative with respect to ``derivative``."""
    factors = []
    for name, kind, level in column:
        slope = None
        if kind == "dummy":
            raw = _column(rows, name)
            chosen, levels = level
            unknown = set(raw) - set(levels)
            if unknown:
                raise ValueError(f"unknown level of {name!r}: {sorted(map(repr, unknown))[0]}")
            value = [1.0 if v == chosen else 0.0 for v in raw]
        else:
            value = _numbers(rows, name)
            if kind == "square":
                slope = [2 * v for v in value]
                value = [v * v for v in value]
            elif kind == "log":
                if any(v <= 0 for v in value):
                    raise ValueError(f"log({name}) needs positive values")
                slope = [1 / v for v in value]
                value = [math.log(v) for v in value]
            else:
                slope = [1.0] * len(value)
        factors.append((value, slope if name == derivative else None))
    if derivative is None:
        return [math.prod(parts) for parts in zip(*(value for value, _ in factors))]
    total = [0.0] * len(rows)
    for i, (_, slope) in enumerate(factors):
        if slope is None:
            continue
        for row in range(len(rows)):
            total[row] += slope[row] * math.prod(
                value[row] for j, (value, _) in enumerate(factors) if j != i)
    return total


def _ids(values: list) -> list[int]:
    seen: dict = {}
    for value in values:
        if value is None or value != value:
            raise ValueError("group labels must not be missing")
        seen.setdefault(value, len(seen))
    return [seen[value] for value in values]


@dataclass(frozen=True)
class Effect:
    """An average marginal effect with its delta-method interval."""

    estimate: float
    std_error: float
    lower: float
    upper: float
    p_value: float


@dataclass(frozen=True)
class Test:
    """Joint test that coefficients are zero: F when ``df2`` is set, else chi-square."""

    statistic: float
    df1: int
    df2: float | None
    p_value: float


@dataclass(frozen=True)
class Correlation:
    correlation: float
    p_value: float
    df: float
    n: int


@dataclass(frozen=True)
class Regression:
    """A fitted model. Dictionaries are keyed by column name, in design order."""

    names: list[str]
    coefficients: dict[str, float]
    std_errors: dict[str, float]
    p_values: dict[str, float]
    intervals: dict[str, tuple[float, float]]
    covariance: list[list[float]]
    n: int
    df: float | None
    r_squared: float | None
    adj_r_squared: float | None
    slopes_test: Test | None
    vif: dict[str, float]
    confidence: float
    log_likelihood: float | None = None
    odds_ratios: dict[str, float] | None = None
    _columns: tuple = field(default=(), repr=False)
    _binary: bool = field(default=False, repr=False)
    _fixed: str | None = field(default=None, repr=False)
    _groups: dict = field(default_factory=dict, repr=False)

    def table(self) -> list[dict]:
        """One row per coefficient, ready for pandas or :class:`abmseed.table.Table`."""
        return [{"term": name, "coefficient": self.coefficients[name],
                 "std_error": self.std_errors[name], "p_value": self.p_values[name],
                 "lower": self.intervals[name][0], "upper": self.intervals[name][1]}
                for name in self.names]

    def _design(self, rows: list, derivative: str | None = None) -> list[tuple]:
        columns = [_values(column, rows, derivative) for column in self._columns]
        if self._fixed is None:
            columns.insert(0, [0.0 if derivative else 1.0] * len(rows))
        return list(zip(*columns))

    def _linear(self, rows: list) -> list[float]:
        beta = [self.coefficients[name] for name in self.names]
        out = [sum(b * v for b, v in zip(beta, line)) for line in self._design(rows)]
        if self._fixed is not None:
            for i, group in enumerate(_column(rows, self._fixed)):
                if group not in self._groups:
                    raise ValueError(f"no intercept was estimated for {self._fixed}={group!r}")
                out[i] += self._groups[group]
        return out

    def predict(self, rows: Any) -> list[float]:
        """Predicted outcomes (probabilities for a logit)."""
        out = self._linear(_records(rows))
        return [_logistic(v) for v in out] if self._binary else out

    def marginal_effect(self, name: str, rows: Any) -> Effect:
        """Change in the predicted outcome per unit of ``name``, averaged over
        ``rows``, accounting for squares, logs and interactions."""
        rows = _records(rows)
        if not any(v == name and kind != "dummy" for column in self._columns
                   for v, kind, _ in column):
            raise ValueError(f"{name!r} is not a numeric variable of this model")
        beta = [self.coefficients[n] for n in self.names]
        slopes = self._design(rows, name)
        size, count = len(beta), len(rows)
        if self._binary:
            estimate, gradient = 0.0, [0.0] * size
            for line, change, eta in zip(self._design(rows), slopes, self._linear(rows)):
                p = _logistic(eta)
                weight = p * (1 - p)
                slope = sum(b * v for b, v in zip(beta, change))
                estimate += weight * slope / count
                for j in range(size):
                    gradient[j] += weight * ((1 - 2 * p) * slope * line[j] + change[j]) / count
        else:
            gradient = [sum(line[j] for line in slopes) / count for j in range(size)]
            estimate = sum(b * g for b, g in zip(beta, gradient))
        variance = sum(gradient[i] * self.covariance[i][j] * gradient[j]
                       for i in range(size) for j in range(size))
        error = math.sqrt(max(variance, 0.0))
        half = _native._regression_critical(self.confidence, self.df) * error
        p_value = (_wald([estimate], [[variance]], [0], self.df).p_value
                   if variance > 0 else float(estimate == 0))
        return Effect(estimate, error, estimate - half, estimate + half, p_value)

    def test(self, names: Sequence[str]) -> Test:
        """Joint test that all the named coefficients are zero."""
        try:
            tested = [self.names.index(name) for name in names]
        except ValueError:
            raise ValueError(f"names must be among {self.names}") from None
        return _wald([self.coefficients[n] for n in self.names], self.covariance, tested, self.df)


def _logistic(value: float) -> float:
    if value >= 0:
        return 1 / (1 + math.exp(-value))
    exp = math.exp(value)
    return exp / (1 + exp)


def _wald(beta: list, covariance: list, tested: list, df: float | None) -> Test:
    raw = json.loads(_native._regression_wald(beta, covariance, tested, df))
    return Test(raw["statistic"], raw["df1"], raw["df2"], raw["p_value"])


def _fit(rows: Any, outcome: str, terms: Sequence[Any], binary: bool, fixed_effects: str | None,
         cluster: str | None, covariance: str | None, confidence: float) -> Regression:
    rows = _records(rows)
    if isinstance(terms, (str, Term, _Dummies, _Product)):
        terms = [terms]
    columns = tuple(column for term in terms for column in _expand(term, rows))
    if not 1 <= len(columns) <= _MAX_COLUMNS:
        raise ValueError(f"expected 1 to {_MAX_COLUMNS} columns")
    labels = [_label(column) for column in columns]
    if len(set(labels)) != len(labels) or _INTERCEPT in labels:
        raise ValueError(f"column names must be distinct and not {_INTERCEPT!r}")
    if covariance is None:
        covariance = "hc1" if cluster is None else "cluster"
    if covariance not in ("classical", "hc1", "cluster"):
        raise ValueError("covariance must be 'classical', 'hc1' or 'cluster'")
    _native._regression_critical(confidence)  # reject a bad confidence before fitting
    group_values = None if fixed_effects is None else _column(rows, fixed_effects)
    options = {
        "covariance": covariance,
        "clusters": None if cluster is None else _ids(_column(rows, cluster)),
        "fixed_effects": None if group_values is None else _ids(group_values),
    }
    matrix = [_values(column, rows) for column in columns]
    response = _numbers(rows, outcome)
    try:
        raw = json.loads(_native._regression_fit(matrix, response, binary, json.dumps(options)))
    except ValueError as error:
        # The estimator numbers columns; report the name instead.
        raise ValueError(re.sub(r"column (\d+)", lambda m: repr(labels[int(m.group(1))]),
                                str(error))) from None
    names = labels if fixed_effects is not None else [_INTERCEPT, *labels]
    beta, errors, df = raw["coefficients"], raw["std_errors"], raw["df"]
    critical = _native._regression_critical(confidence, df)
    p_values = {
        name: _wald(beta, raw["covariance"], [i], df).p_value if errors[i] > 0
        else float(beta[i] == 0)
        for i, name in enumerate(names)}
    slopes = raw["slopes"]
    return Regression(
        names=names,
        coefficients=dict(zip(names, beta)),
        std_errors=dict(zip(names, errors)),
        p_values=p_values,
        intervals={name: (b - critical * e, b + critical * e)
                   for name, b, e in zip(names, beta, errors)},
        covariance=raw["covariance"],
        n=raw["observations"],
        df=df,
        r_squared=raw["r_squared"],
        adj_r_squared=raw["adj_r_squared"],
        slopes_test=None if slopes is None else Test(
            slopes["statistic"], slopes["df1"], slopes["df2"], slopes["p_value"]),
        vif=dict(zip(labels, raw["vif"])),
        confidence=confidence,
        log_likelihood=raw["log_likelihood"],
        odds_ratios={n: _exp(b) for n, b in zip(names[1:], beta[1:])} if binary else None,
        _columns=columns,
        _binary=binary,
        _fixed=fixed_effects,
        _groups={} if group_values is None else dict(
            zip(dict.fromkeys(group_values), raw["group_intercepts"])),
    )


def _exp(value: float) -> float:
    return math.exp(value) if value < 709 else math.inf


def ols(rows: Any, outcome: str, terms: Sequence[Any], *, fixed_effects: str | None = None,
        cluster: str | None = None, covariance: str | None = None,
        confidence: float = 0.95) -> Regression:
    """Least squares of ``outcome`` on ``terms`` and an intercept.

    ``fixed_effects`` names a column whose groups each get their own intercept
    (for runs that share seeds across parameter settings, the seed).
    ``cluster`` names a column whose groups may have correlated errors, such as
    the run when several ticks of each run are observed. The covariance is
    ``"hc1"`` (robust to unequal variance) unless ``cluster`` is given.
    """
    return _fit(rows, outcome, terms, False, fixed_effects, cluster, covariance, confidence)


def logit(rows: Any, outcome: str, terms: Sequence[Any], *, cluster: str | None = None,
          covariance: str | None = None, confidence: float = 0.95) -> Regression:
    """Logistic regression of a 0/1 (or boolean) ``outcome``.

    ``odds_ratios`` holds ``exp(coefficient)``; use ``marginal_effect`` for
    changes in probability. Raises ``ValueError`` when a term predicts the
    outcome perfectly, because no finite estimate exists.
    """
    return _fit(rows, outcome, terms, True, None, cluster, covariance, confidence)


def partial_correlation(rows: Any, x: str, y: str, controls: Sequence[str] = (), *,
                        rank: bool = False) -> Correlation:
    """Correlation of ``x`` and ``y`` after removing the linear effect of
    ``controls``; with ``rank=True``, of their ranks (PRCC)."""
    rows = _records(rows)
    if isinstance(controls, str):
        controls = [controls]
    if len(controls) > _MAX_COLUMNS or x == y or x in controls or y in controls:
        raise ValueError("x, y and the controls must be distinct")
    raw = json.loads(_native._regression_partial(
        _numbers(rows, x), _numbers(rows, y), [_numbers(rows, c) for c in controls], bool(rank)))
    return Correlation(raw["correlation"], raw["p_value"], raw["df"], raw["observations"])
