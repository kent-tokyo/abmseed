"""Oversized requests raise ValueError instead of aborting the interpreter."""

import json

import abmseed
import abmseed.abmseed as native

SPACE = [("x", 0.0, 1.0)]


def rejected(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def model(values, seed=None):
    return [values[0]]


def housing(change):
    config = json.loads(native._housing_default_config())
    change(config)
    return native._HousingMarket(json.dumps(config), None, 1)


rejected(lambda: native._latin_hypercube(SPACE, 2**31, 1))
rejected(lambda: native._latin_hypercube(SPACE, 2**32, 1))
rejected(lambda: native._sobol_design(SPACE, 2**40, 1))
rejected(lambda: native._sobol_design(SPACE, 2**40, 1, True))
rejected(lambda: native._sobol_quasi(SPACE, model, 2**62, 8, 1))
rejected(lambda: native._sobol_quasi(SPACE, model, 8, 2**60, 1))
rejected(lambda: native._sobol(SPACE, model, 2**64 - 1, 8, 1))
rejected(lambda: native._sobol(SPACE, model, 8, 2**60, 1))
rejected(lambda: native._morris(SPACE, model, 2**60, 4, 1))
rejected(lambda: native._morris(SPACE, model, 4, 4, 1, 2**40))
options = dict(particles=2**60, generations=3, quantile=0.5, min_tolerance=0.0,
               min_acceptance=0.0, max_simulations=2**62, seed=1)
rejected(lambda: native._abc_smc(SPACE, model, [0.5], [1.0], json.dumps(options)))
rejected(lambda: native._housing_simulate(None, None, [1], 0, 2**40, 2**40))
rejected(lambda: native._housing_simulate(None, None, [1], 2**64 - 1, 1, 1))
rejected(lambda: native._HousingMarket(None, None, 1).run(2**64 - 1))
rejected(lambda: housing(lambda c: c["regions"][0].update(initial_owners=2**32 - 1)))
rejected(lambda: housing(lambda c: c["regions"][0].update(households_per_tick=2**32 - 1)))
rejected(lambda: housing(lambda c: c["regions"][0].update(new_builds_per_tick=2**32 - 1)))
rejected(lambda: housing(lambda c: c.update(base_annual_rate_bps=2**64 - 1)))
rejected(lambda: abmseed.RandomWalk(1, 1, 1).step_series(2**32 - 1))
rejected(lambda: abmseed.Schelling(4, 4, 50, 50, 1).step_sampled(2**32 - 1, 1))
rejected(lambda: abmseed.bootstrap_mean([1.0, 2.0], 1, 0.95, 2**32 - 1))

# "Never" stays a valid patience, lookback and window.
endless = 2**64 - 1
market = housing(lambda c: c.update(patience=endless, switch_after=endless,
                                    expectation_lookback=endless, index_window=endless))
assert len(json.loads(market.run(6))) == 6
print("limits ok")
