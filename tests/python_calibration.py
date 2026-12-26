"""Exercise abmseed.calibration and abmseed.housing from the installed wheel."""
import math
import random

from abmseed import calibration as cal
from abmseed import housing

# Sobol: Ishigami function against its analytic indices.
PI = math.pi
ISHIGAMI = {"x1": (-PI, PI), "x2": (-PI, PI), "x3": (-PI, PI)}


def ishigami(x):
    return math.sin(x[0]) + 7 * math.sin(x[1]) ** 2 + 0.1 * x[2] ** 4 * math.sin(x[0])


indices = cal.sobol(ishigami, ISHIGAMI, n=8192, resamples=50, seed=3)
expected_first = [0.3139, 0.4424, 0.0]
expected_total = [0.5576, 0.4424, 0.2437]
for s, first, total in zip(indices, expected_first, expected_total):
    assert abs(s.first - first) < 0.03, (s, first)
    assert abs(s.total - total) < 0.03, (s, total)
    assert s.first_interval[0] <= s.first_interval[1]
# Thread count does not change results, and the split API agrees.
assert cal.sobol(ishigami, ISHIGAMI, n=256, resamples=20, seed=1, threads=1) == \
    cal.sobol(ishigami, ISHIGAMI, n=256, resamples=20, seed=1)
design = cal.sobol_design(ISHIGAMI, 256, seed=1)
split = cal.sobol_from_outputs(
    ISHIGAMI, [ishigami(p) for p in design.a], [ishigami(p) for p in design.b],
    [[ishigami(p) for p in m] for m in design.ab], resamples=20, seed=1)
assert split == cal.sobol(ishigami, ISHIGAMI, n=256, resamples=20, seed=1)

# Morris: effects are per unit of each parameter's range.
effects = cal.morris(lambda v: [2 * v[0], v[1] * v[1]], {"a": (0, 10), "b": (0, 1)},
                     trajectories=10, seed=5)
a0 = next(e for e in effects if e.parameter == "a" and e.output == 0)
b0 = next(e for e in effects if e.parameter == "b" and e.output == 0)
assert abs(a0.mu_star - 20) < 1e-9 and a0.sigma < 1e-9 and b0.mu_star == 0
assert len(effects) == 4

# ABC-SMC: mean of a normal sample.


def normal_mean(values, seed):
    rng = random.Random(seed)
    return [sum(rng.gauss(values[0], 1.0) for _ in range(20)) / 20]


abc = cal.abc_smc(normal_mean, {"mu": (-3, 3)}, [0.8], particles=200, generations=4,
                  seed=11)
assert abc.parameters == ["mu"]
assert abs(abc.mean()["mu"] - 0.8) < 0.3, abc.mean()
assert abs(sum(abc.samples()[1]) - 1) < 1e-9
assert abc.simulations >= 200 * 5
assert abc.quantile("mu", 0.05) < abc.quantile("mu", 0.95)
assert abc.posterior["tolerance"] < abc.generations[0]["tolerance"]
assert abc == cal.abc_smc(normal_mean, {"mu": (-3, 3)}, [0.8], particles=200,
                          generations=4, seed=11, threads=2)

# Regression adjustment narrows the posterior; the full kernel also works.
few = cal.abc_smc(normal_mean, {"mu": (-3, 3)}, [0.8], particles=300, generations=2,
                  seed=11, kernel="full")
adjusted = cal.regression_adjust(few, {"mu": (-3, 3)}, [0.8])


def spread(result):
    center = result.mean()["mu"]
    return sum(w * (v[0] - center) ** 2 for v, w in zip(*result.samples())) ** 0.5


assert spread(adjusted) < 0.7 * spread(few), (spread(adjusted), spread(few))
assert adjusted.generations[:-1] == few.generations[:-1]
assert adjusted.posterior["tolerance"] == few.posterior["tolerance"]
try:
    cal.abc_smc(normal_mean, {"mu": (-3, 3)}, [0.8], particles=10, kernel="round")
except ValueError:
    pass
else:
    raise AssertionError("unknown kernel accepted")

# Calibration: a quadratic bowl.
fit = cal.calibrate(lambda v: (v[0] - 0.3) ** 2 + (v[1] - 0.7) ** 2,
                    {"x": (0, 1), "y": (0, 1)}, refinement_rounds=30)
assert abs(fit.best["x"] - 0.3) < 1e-3 and abs(fit.best["y"] - 0.7) < 1e-3, fit
assert fit.loss == min(loss for _, loss in fit.evaluations)
assert len(cal.latin_hypercube({"x": (0, 1)}, 8, seed=2)) == 8

# Python exceptions propagate.
for bad in (lambda v: 1 / 0, lambda v: "not a number"):
    try:
        cal.morris(bad, {"a": (0, 1)}, trajectories=2)
    except (ZeroDivisionError, TypeError):
        pass
    else:
        raise AssertionError("model error was swallowed")
try:
    cal.sobol(ishigami, {"x": (1, 0)}, n=8)
except ValueError:
    pass
else:
    raise AssertionError("invalid bounds accepted")

# Scrambled Sobol sampling.
quasi = cal.sobol(ishigami, ISHIGAMI, n=1024, seed=3, sampling="sobol")
assert all(abs(s.first - f) < 0.03 for s, f in zip(quasi, expected_first)), quasi
assert math.isnan(quasi[0].first_interval[0])
replicated = cal.sobol(ishigami, ISHIGAMI, n=256, seed=3, sampling="sobol", replicates=4)
assert replicated[0].first_interval[0] <= replicated[0].first <= replicated[0].first_interval[1]
design = cal.sobol_design(ISHIGAMI, 64, seed=1, sampling="sobol")
assert len(design.a) == 64 and len(design.ab) == 3
for bad in ({"sampling": "grid"}, {"sampling": "sobol", "resamples": 5},
            {"sampling": "sobol", "n": 100}, {"replicates": 3}):
    try:
        cal.sobol(ishigami, ISHIGAMI, **{"n": 64, **bad})
    except ValueError:
        pass
    else:
        raise AssertionError(f"accepted {bad}")

# The evolution strategy follows a correlated valley further.


def valley(v):
    return 100 * (sum(v) - 1.2) ** 2 + sum((x - 0.3) ** 2 for x in v)


box = {name: (0, 1) for name in "abcd"}
settings = dict(refinement_rounds=80, seed=1)
pattern = cal.calibrate(valley, box, **settings)
evolved = cal.calibrate(valley, box, method="evolution", **settings)
assert evolved.loss < 0.1 * pattern.loss, (evolved.loss, pattern.loss)
assert len(evolved.evaluations) <= 32 + 8 * 80

# Targets.
targets = cal.targets_from_csv("series,period,value\na,0,1.0\na,1,2.0\nb,0,5\n")
assert cal.targets_from_csv(cal.targets_to_csv(targets)) == targets
assert cal.target_loss(targets, {"a": {0: 1.0, 1: 2.0}, "b": {0: 5.0}}).total == 0
assert cal.target_loss(targets, {"a": {0: 2.0, 1: 2.0}, "b": {0: 5.0}}).total > 0

# Housing model.
config = housing.default_config()
assert [r["name"] for r in config["regions"]] == ["center", "inner", "suburb"]
model = housing.HousingMarket(config, seed=4)
first = model.step()
months = model.run(23)
assert model.tick == 24 and len(months) == 23 and len(model.observations()) == 24
assert first == model.observations()[0]
assert model.config() == config
assert model.owners_in(0) > 0
again = housing.HousingMarket(seed=4)
again.run(24)
assert again.observations() == model.observations()

shock = housing.scenario(annual_rate_bps=housing.path(150, (12, 400, 6)))
shocked = housing.HousingMarket(config, shock, seed=4)
shocked.run(24)
rates = [o["annual_rate_bps"] for o in shocked.observations()]
assert rates[11] == 150 and rates[-1] == 400
assert shocked.observations()[:12] == model.observations()[:12]

space = housing.default_space()
assert "demand_scale" in space
tuned = housing.configure({"demand_scale": 1.2, "buyer_power_bps": 4000})
assert tuned["regions"][0]["households_per_tick"] == round(
    config["regions"][0]["households_per_tick"] * 1.2)
try:
    housing.configure({"no_such_parameter": 1})
except ValueError:
    pass
else:
    raise AssertionError("unknown parameter accepted")

series = housing.simulate(config, shock, seeds=[1, 2], periods=4)
assert "center.price_index" in series and sorted(series["center.price_index"]) == [0, 1, 2, 3]
assert series == housing.simulate(config, shock, seeds=[1, 2], periods=4, threads=1)
observed = cal.targets_from_series(series, mean_normalized=[
    n for n in series if n.endswith((".sales", ".new_listings", ".inventory"))])
assert cal.target_loss(observed, series).total == 0

# Calibrate the housing model on its own synthetic output, end to end.
names = {"demand_scale": space["demand_scale"]}


def loss(values):
    sim = housing.simulate(housing.configure(dict(zip(names, values))), shock,
                           seeds=[1, 2], periods=4)
    return cal.target_loss(observed, sim).total


fit = cal.calibrate(loss, names, initial_points=4, refinement_rounds=2)
assert fit.loss <= loss([0.5])

csv = "種類,市区町村名,取引価格（総額）,面積（㎡）,取引時期\n" \
      "中古マンション等,千代田区,70000000,70,2024年第1四半期\n" \
      "中古マンション等,千代田区,84000000,70,2024年第2四半期\n" \
      "宅地(土地),千代田区,1,1,2024年第1四半期\n"
mlit, counts = housing.mlit_targets(csv, {"千代田区": "center"}, start=(2024, 1))
assert counts == {"rows": 3, "used": 2, "other_kind": 1, "unmapped_region": 0, "unparsed": 0}
assert mlit["series"]["center.price_index"]["points"] == {"0": 70000000.0, "1": 84000000.0}

def rejects(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{call.__name__}{args}{kwargs} was accepted")


typo = housing.scenario(annual_rate_bp=300)
rejects(housing.HousingMarket, config, typo)
rejects(housing.simulate, config, typo, periods=1)
rejects(housing.HousingMarket, {**config, "resale_hazard_bp": 1})
rejects(housing.path, 150.7)
rejects(housing.path, 150, (1.5, 200))
rejects(housing.path, 150, (1, 200, 3, 4))
rejects(housing.scenario, annual_rate_bps=150.5)
assert housing.path(150.0, (1, 200)) == housing.path(150, (1, 200))
for bad in (dict(typical_area_m2=-70.0), dict(typical_area_m2=float("nan")),
            dict(typical_area_m2=0.0)):
    rejects(housing.mlit_targets, csv, {"千代田区": "center"}, start=(2024, 1), **bad)
for quarter in (0, 5):
    rejects(housing.mlit_targets, csv, {"千代田区": "center"}, start=(2024, quarter))
print("calibration and housing bindings ok")
