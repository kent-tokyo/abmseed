"""The sample housing-market model (Rust crate ``abmseed-housing``).

Regions with households, investors, developers, mortgages under payment
and loan-to-value limits, owner resales, bargaining and price expectations.
One tick is one month. The defaults are an illustrative three-region
market, not a calibrated forecast of any real market.

Configurations and scenarios are plain dicts (the Rust types' JSON form),
so they can be saved, diffed and edited::

    from abmseed import housing
    config = housing.default_config()
    shock = housing.scenario(annual_rate_bps=housing.path(150, (24, 250)))
    model = housing.HousingMarket(config, shock, seed=1)
    months = model.run(60)
    months[-1]["regions"][0]["index"]

:func:`simulate` returns per-period series named ``{region}.{metric}`` that
:func:`abmseed.calibration.target_loss` compares with observed data, and
:func:`default_space` lists parameters :func:`configure` understands, for
:mod:`abmseed.calibration`.
"""
from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from . import abmseed as _native

__all__ = [
    "ANNUAL_RATE", "DEMAND", "INCOME", "HousingMarket", "default_config", "default_space",
    "configure", "path", "scenario", "simulate", "mlit_targets",
]

ANNUAL_RATE = "annual_rate_bps"
"""Scenario key: annual mortgage and investor funding rate, basis points."""
DEMAND = "demand_bps"
"""Scenario key: household and investor arrivals, bps of configured (10000 = unchanged)."""
INCOME = "income_bps"
"""Scenario key: household income, bps of the drawn income (10000 = unchanged)."""


def _dump(value: Mapping | None) -> str | None:
    return None if value is None else json.dumps(value)


def default_config() -> dict:
    """The three-region illustrative configuration."""
    return json.loads(_native._housing_default_config())


def default_space() -> dict[str, tuple[float, float]]:
    """Behavioural parameters :func:`configure` understands, with search ranges."""
    return {name: (low, high) for name, low, high in _native._housing_default_space()}


def configure(values: Mapping[str, float], base: Mapping | None = None) -> dict:
    """``base`` (default config) with named parameters set; scales apply to ``base``."""
    names = list(values)
    return json.loads(_native._housing_configure(
        names, [float(values[n]) for n in names], _dump(base)))


def _integer(value: Any, label: str) -> int:
    """``value`` as an int, without silently dropping a fraction."""
    number = int(value)
    if isinstance(value, str) or number != value:
        raise ValueError(f"{label} must be an integer, got {value!r}")
    return number


def path(initial: int, *changes: Sequence[int]) -> dict:
    """An integer path: ``initial``, then ``(at, value)`` steps or ``(at, value, ramp)`` ramps."""
    out = []
    for change in changes:
        if len(change) not in (2, 3):
            raise ValueError("a change is (at, value) or (at, value, ramp)")
        at, value, *rest = change
        out.append({"at": _integer(at, "at"), "value": _integer(value, "value"),
                    "ramp": _integer(rest[0], "ramp") if rest else 0})
    return {"initial": _integer(initial, "initial"), "changes": out}


def scenario(name: str = "scenario", **paths: int | Mapping) -> dict:
    """A scenario from keyword paths, e.g. ``annual_rate_bps=path(150, (24, 250))``.

    A number is a constant path and must be a whole number. :class:`HousingMarket`
    and :func:`simulate` accept only :data:`ANNUAL_RATE`, :data:`DEMAND` and
    :data:`INCOME` and raise ``ValueError`` for any other key.
    """
    return {"name": name,
            "paths": {key: dict(value) if isinstance(value, Mapping) else path(value)
                      for key, value in paths.items()}}


class HousingMarket:
    """One reproducible run of the housing model."""

    def __init__(self, config: Mapping | None = None, scenario: Mapping | None = None,
                 seed: int = 0):
        self._model = _native._HousingMarket(_dump(config), _dump(scenario), seed)

    @property
    def tick(self) -> int:
        """Months simulated so far."""
        return self._model.tick

    def step(self) -> dict:
        """Advance one month and return its observation."""
        return self.run(1)[0]

    def run(self, months: int) -> list[dict]:
        """Advance ``months`` months and return their observations."""
        return json.loads(self._model.run(months))

    def observations(self) -> list[dict]:
        """Every observation so far: ``tick``, ``annual_rate_bps`` and per-region data."""
        return json.loads(self._model.observations())

    def config(self) -> dict:
        return json.loads(self._model.config())

    def owners_in(self, region: int) -> int:
        return self._model.owners_in(region)


def simulate(config: Mapping | None = None, scenario: Mapping | None = None, *,
             seeds: Sequence[int] = (1, 2, 3), burn_in: int = 12, months: int = 3,
             periods: int = 12, threads: int | None = None) -> dict[str, dict[int, float]]:
    """Mean per-period series over ``seeds`` (runs in parallel).

    Period ``p`` covers months ``burn_in + p * months`` onwards. Flows are
    summed per period, levels averaged. Names are ``{region}.{metric}`` with
    metrics ``price_index``, ``sales``, ``new_listings``, ``inventory``,
    ``sale_to_list`` and ``time_on_market``.
    """
    raw = json.loads(_native._housing_simulate(
        _dump(config), _dump(scenario), [int(s) for s in seeds], burn_in, months, periods,
        threads))
    return {name: {int(p): v for p, v in points.items()} for name, points in raw.items()}


def mlit_targets(csv: str, regions: Mapping[str, str], *, start: tuple[int, int],
                 kind: str = "中古マンション等", typical_area_m2: float = 70.0,
                 columns: Sequence[str] | None = None) -> tuple[dict, dict[str, int]]:
    """Quarterly ``{region}.price_index`` targets from MLIT transaction-price CSV text.

    ``regions`` maps municipality names to model regions; ``start`` is the
    (year, quarter) of period 0. The text must be UTF-8 (convert Shift_JIS
    downloads first). Returns the target set and import counts. The median
    price per square metre is not quality adjusted.
    """
    targets, counts = _native._housing_mlit_targets(
        csv, dict(regions), kind, typical_area_m2, tuple(start),
        None if columns is None else list(columns))
    keys = ("rows", "used", "other_kind", "unmapped_region", "unparsed")
    return json.loads(targets), dict(zip(keys, counts))
