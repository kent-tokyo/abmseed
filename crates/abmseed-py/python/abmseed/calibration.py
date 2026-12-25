"""Sensitivity analysis, calibration and Bayesian inference for any model.

Parameters are given as a mapping ``{name: (min, max)}`` in a fixed order.
Models are plain Python callables that receive a list of parameter values
(in that order) and return one number or a sequence of numbers:

* :func:`morris` screens which parameters matter (elementary effects).
* :func:`sobol` measures first-order and total variance shares.
* :func:`abc_smc` draws an approximate posterior given observed summaries.
* :func:`calibrate` minimizes a loss with a Latin hypercube and pattern
  search.

The designs and estimators are the Rust ``abmseed-calibration`` crate, so
Python, Rust and the published scipy cross-checks give the same numbers for
the same seed. Evaluations run on Rayon worker threads: a model that calls
abmseed simulations (which release the GIL) runs in parallel, and results
are always returned in design order, so they do not depend on ``threads``.
Pass ``threads=1`` for a model that is not thread safe. Models must be
deterministic for their inputs (use the ``seed`` that :func:`abc_smc`
passes) for results to be reproducible.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from . import abmseed as _native

Parameters = Mapping[str, tuple[float, float]]
Series = Mapping[str, Mapping[int, float]]

__all__ = [
    "MorrisEffect", "SobolIndex", "SobolDesign", "AbcResult", "CalibrationResult",
    "LossReport", "latin_hypercube", "morris", "sobol", "sobol_design",
    "sobol_from_outputs", "abc_smc", "regression_adjust", "calibrate", "targets_from_csv",
    "targets_to_csv", "targets_from_series", "target_loss",
]


def _space(parameters: Parameters) -> list[tuple[str, float, float]]:
    if not isinstance(parameters, Mapping):
        raise TypeError("parameters must be a mapping {name: (min, max)}")
    out = []
    for name, bounds in parameters.items():
        low, high = bounds
        out.append((str(name), float(low), float(high)))
    return out


@dataclass(frozen=True)
class MorrisEffect:
    parameter: str
    output: int
    mu: float
    """Mean elementary effect per unit of the parameter's range (signed)."""
    mu_star: float
    """Mean absolute elementary effect: overall importance."""
    sigma: float
    """Spread of the effects: non-linearity or interactions."""


@dataclass(frozen=True)
class SobolIndex:
    parameter: str
    output: int
    first: float
    total: float
    first_interval: tuple[float, float]
    """95% bootstrap interval (NaN without resamples)."""
    total_interval: tuple[float, float]


@dataclass(frozen=True)
class SobolDesign:
    """Saltelli sample matrices; evaluate ``a``, ``b`` and every ``ab[i]``."""
    a: list[list[float]]
    b: list[list[float]]
    ab: list[list[list[float]]]


def latin_hypercube(parameters: Parameters, n: int, *, seed: int = 0) -> list[list[float]]:
    """A reproducible Latin hypercube of ``n`` points."""
    return _native._latin_hypercube(_space(parameters), n, seed)


def morris(model: Callable[[list[float]], Any], parameters: Parameters, *,
           trajectories: int = 20, levels: int = 4, seed: int = 0,
           threads: int | None = None) -> list[MorrisEffect]:
    """Morris elementary-effects screening: ``trajectories * (k + 1)`` runs."""
    rows = _native._morris(_space(parameters), model, trajectories, levels, seed, threads)
    return [MorrisEffect(*row) for row in rows]


def _sobol_rows(rows) -> list[SobolIndex]:
    return [SobolIndex(p, o, f, t, tuple(fi), tuple(ti)) for p, o, f, t, fi, ti in rows]


def _quasi(sampling: str) -> bool:
    if sampling not in ("random", "sobol"):
        raise ValueError('sampling must be "random" or "sobol"')
    return sampling == "sobol"


def sobol(model: Callable[[list[float]], Any], parameters: Parameters, *, n: int = 1024,
          resamples: int = 0, seed: int = 0, threads: int | None = None,
          sampling: str = "random", replicates: int = 1) -> list[SobolIndex]:
    """Saltelli/Jansen Sobol indices with ``n * (k + 2)`` model runs.

    Matches ``scipy.stats.sobol_indices(method="saltelli_2010")`` on the same
    design. ``resamples`` bootstrap resamples give 95% intervals.

    ``sampling="sobol"`` uses scrambled Sobol points, much more accurate for
    smooth models (``n`` a power of two, at most 32 parameters). It takes no
    ``resamples``: ``replicates`` independent scramblings are averaged and give
    95% t intervals, for ``replicates * n * (k + 2)`` model runs.
    """
    if _quasi(sampling):
        if resamples:
            raise ValueError('sampling="sobol" takes replicates, not resamples')
        rows = _native._sobol_quasi(_space(parameters), model, n, replicates, seed, threads)
    elif replicates != 1:
        raise ValueError('replicates needs sampling="sobol"')
    else:
        rows = _native._sobol(_space(parameters), model, n, resamples, seed, threads)
    return _sobol_rows(rows)


def sobol_design(parameters: Parameters, n: int, *, seed: int = 0,
                 sampling: str = "random") -> SobolDesign:
    """The design :func:`sobol` evaluates, for vectorized or external models."""
    return SobolDesign(*_native._sobol_design(_space(parameters), n, seed, _quasi(sampling)))


def _matrix(rows) -> list[list[float]]:
    return [[float(v) for v in (row if hasattr(row, "__len__") else [row])] for row in rows]


def sobol_from_outputs(parameters: Parameters, f_a: Sequence, f_b: Sequence,
                       f_ab: Sequence[Sequence], *, resamples: int = 0,
                       seed: int = 0) -> list[SobolIndex]:
    """Sobol indices from outputs on a :func:`sobol_design` (rows may be scalars)."""
    rows = _native._sobol_from_outputs(
        _space(parameters), _matrix(f_a), _matrix(f_b), [_matrix(f) for f in f_ab],
        resamples, seed)
    return _sobol_rows(rows)


@dataclass(frozen=True)
class AbcResult:
    parameters: list[str]
    generations: list[dict]
    """Each generation: ``tolerance``, ``particles`` (``values``, ``weight``,
    ``distance``), ``simulations`` and ``effective_size``."""
    stopped: str

    @property
    def posterior(self) -> dict:
        return self.generations[-1]

    @property
    def simulations(self) -> int:
        return sum(g["simulations"] for g in self.generations)

    def samples(self) -> tuple[list[list[float]], list[float]]:
        """Final particle values and their normalized weights."""
        particles = self.posterior["particles"]
        return [p["values"] for p in particles], [p["weight"] for p in particles]

    def mean(self) -> dict[str, float]:
        values, weights = self.samples()
        return {name: sum(w * v[i] for v, w in zip(values, weights))
                for i, name in enumerate(self.parameters)}

    def quantile(self, parameter: str, q: float) -> float:
        """Weighted quantile of one parameter of the final generation."""
        i = self.parameters.index(parameter)
        values, weights = self.samples()
        pairs = sorted((v[i], w) for v, w in zip(values, weights))
        total = 0.0
        for x, w in pairs:
            total += w
            if total >= q:
                return x
        return pairs[-1][0]


def abc_smc(model: Callable[[list[float], int], Any], parameters: Parameters,
            observed: Sequence[float], *, scale: Sequence[float] | None = None,
            particles: int = 500, generations: int = 8, quantile: float = 0.5,
            min_tolerance: float = 0.0, min_acceptance: float = 0.01,
            max_simulations: int = 1_000_000, seed: int = 0,
            kernel: str = "componentwise", threads: int | None = None) -> AbcResult:
    """ABC-SMC with adaptive tolerances and a uniform prior on ``parameters``.

    ``model(values, seed)`` returns summary statistics compared with
    ``observed`` by Euclidean distance after dividing by ``scale`` (default
    ones). Every proposal gets its own seed derived from ``seed``.

    ``kernel="full"`` perturbs with the full weighted covariance, which needs
    fewer model runs when parameters are correlated.
    """
    observed = [float(v) for v in observed]
    scale = [1.0] * len(observed) if scale is None else [float(v) for v in scale]
    options = dict(particles=particles, generations=generations, quantile=quantile,
                   min_tolerance=min_tolerance, min_acceptance=min_acceptance,
                   max_simulations=max_simulations, seed=seed, kernel=kernel)
    raw = json.loads(_native._abc_smc(_space(parameters), model, observed, scale,
                                      json.dumps(options), threads))
    for generation in raw["generations"]:
        if generation["tolerance"] is None:  # JSON has no infinity (the prior).
            generation["tolerance"] = math.inf
    return AbcResult(raw["parameters"], raw["generations"], raw["stopped"])


def regression_adjust(result: AbcResult, parameters: Parameters,
                      observed: Sequence[float], *,
                      scale: Sequence[float] | None = None) -> AbcResult:
    """``result`` with its final generation corrected by local-linear regression.

    ABC accepts statistics that are only near ``observed``, which widens the
    posterior. Pass the ``parameters``, ``observed`` and ``scale`` given to
    :func:`abc_smc`. Raises ``ValueError`` when the statistics are constant or
    collinear.
    """
    observed = [float(v) for v in observed]
    scale = [1.0] * len(observed) if scale is None else [float(v) for v in scale]
    posterior = result.posterior
    raw = json.loads(_native._abc_adjust(
        _space(parameters), json.dumps({**posterior, "tolerance": 0.0}), observed, scale))
    raw["tolerance"] = posterior["tolerance"]
    return AbcResult(result.parameters, [*result.generations[:-1], raw], result.stopped)


@dataclass(frozen=True)
class CalibrationResult:
    names: list[str]
    best: dict[str, float]
    loss: float
    evaluations: list[tuple[list[float], float]] = field(repr=False)
    """Every ``(values, loss)`` in the order evaluated."""


def calibrate(objective: Callable[[list[float]], float], parameters: Parameters, *,
              initial_points: int = 32, refinement_rounds: int = 12,
              initial_step: float = 0.125, seed: int = 0, method: str = "pattern_search",
              threads: int | None = None) -> CalibrationResult:
    """Minimize ``objective`` with a Latin hypercube then a local search.

    ``method="pattern_search"`` (default) moves one parameter at a time;
    ``method="evolution"`` (MA-ES) learns correlations between parameters and
    uses at most the same number of evaluations.

    Non-finite losses never win. Average several model seeds inside the
    objective so noise does not dominate.
    """
    options = dict(initial_points=initial_points, refinement_rounds=refinement_rounds,
                   initial_step=initial_step, design_seed=seed, method=method)
    raw = json.loads(_native._calibrate(_space(parameters), objective,
                                        json.dumps(options), threads))
    best = raw["best"]
    return CalibrationResult(
        raw["names"], dict(zip(raw["names"], best["values"])), best["loss"],
        [(e["values"], e["loss"]) for e in raw["evaluations"]])


# Targets: observed series keyed "name" -> {period: value}.

@dataclass(frozen=True)
class LossReport:
    total: float
    series: dict[str, float]


def targets_from_csv(text: str) -> dict:
    """Parse long CSV ``series,period,value[,weight]`` into a target set."""
    return json.loads(_native._targets_from_csv(text))


def targets_to_csv(targets: Mapping) -> str:
    return _native._targets_to_csv(json.dumps(targets))


def targets_from_series(series: Series, *, mean_normalized: Sequence[str] = ()) -> dict:
    """A target set from series; names in ``mean_normalized`` are compared by shape."""
    return {"series": {name: {"normalization": "mean" if name in mean_normalized else "level",
                              "weight": 1.0,
                              "points": {str(p): float(v) for p, v in points.items()}}
                       for name, points in series.items()}}


def _series_json(series: Series) -> str:
    return json.dumps({name: {str(p): float(v) for p, v in points.items()}
                       for name, points in series.items()})


def target_loss(targets: Mapping, simulated: Series) -> LossReport:
    """Weighted relative RMSE of ``simulated`` against ``targets``."""
    raw = json.loads(_native._target_loss(json.dumps(targets), _series_json(simulated)))
    return LossReport(raw["total"], raw["series"])
