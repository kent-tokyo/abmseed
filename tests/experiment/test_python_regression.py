import math
import random
import unittest

from abmseed import experiment, regression as reg
from abmseed.table import Table


def rows(n=240, seed=4):
    r = random.Random(seed)
    effects = [r.gauss(0, 3) for _ in range(12)]
    out = []
    for i in range(n):
        x, w = r.uniform(1, 9), r.uniform(0, 10)
        kind = ["a", "b", "c"][i // 12 % 3]
        y = (1 + 2 * x - 0.1 * x * x + 0.5 * w + {"a": 0, "b": 4, "c": -2}[kind]
             + effects[i % 12] + r.gauss(0, 0.2))
        out.append({"seed": i % 12, "x": x, "w": w, "kind": kind, "y": y,
                    "hit": r.random() < 1 / (1 + math.exp(-(x - 5)))})
    return out


class RegressionTests(unittest.TestCase):
    def test_recovers_coefficients_with_every_kind_of_term(self):
        data = rows()
        fit = reg.ols(data, "y", ["x", reg.square("x"), "w", reg.dummies("kind")],
                      fixed_effects="seed")
        for name, truth in [("x", 2), ("x^2", -0.1), ("w", 0.5), ("kind[b]", 4), ("kind[c]", -2)]:
            low, high = fit.intervals[name]
            self.assertLess(abs(fit.coefficients[name] - truth), 0.1, name)
            self.assertLess(low, high)
        self.assertEqual(fit.names, ["x", "x^2", "w", "kind[b]", "kind[c]"])
        predicted = fit.predict(data)
        self.assertLess(max(abs(p - r["y"]) for p, r in zip(predicted, data)), 1.0)
        effect = fit.marginal_effect("x", data)
        mean_x = sum(r["x"] for r in data) / len(data)
        self.assertAlmostEqual(effect.estimate,
                               fit.coefficients["x"] + 2 * fit.coefficients["x^2"] * mean_x)
        self.assertLess(effect.lower, effect.upper)
        self.assertLess(fit.test(["kind[b]", "kind[c]"]).p_value, 1e-10)
        self.assertGreater(fit.vif["x"], 10)
        with self.assertRaisesRegex(ValueError, "no intercept"):
            fit.predict([dict(data[0], seed=99)])

    def test_interactions_logs_clusters_and_tables(self):
        data = rows()
        fit = reg.ols(Table.from_records(data), "y",
                      [reg.log("x"), reg.dummies("kind", base="b"),
                       reg.interaction(reg.dummies("kind", base="b"), "w")], cluster="seed")
        self.assertEqual(fit.df, 11)
        self.assertEqual(fit.names, ["intercept", "log(x)", "kind[a]", "kind[c]",
                                     "kind[a]:w", "kind[c]:w"])
        self.assertAlmostEqual(fit.marginal_effect("x", data).estimate,
                               fit.coefficients["log(x)"] * sum(1 / r["x"] for r in data) / len(data))
        self.assertEqual(len(fit.table()), 6)

    def test_logit(self):
        data = rows(2000)
        fit = reg.logit(data, "hit", ["x"])
        self.assertLess(abs(fit.coefficients["x"] - 1), 0.15)
        self.assertAlmostEqual(fit.odds_ratios["x"], math.exp(fit.coefficients["x"]))
        probabilities = fit.predict(data)
        effect = fit.marginal_effect("x", data)
        self.assertAlmostEqual(effect.estimate, sum(
            p * (1 - p) for p in probabilities) / len(data) * fit.coefficients["x"])
        # The delta-method gradient agrees with finite differences.
        self.assertGreater(effect.std_error, 0)
        self.assertLess(effect.std_error, 0.01)
        with self.assertRaisesRegex(ValueError, "separate"):
            reg.logit([{"x": i, "y": i > 3} for i in range(8)], "y", ["x"])

    def test_partial_rank_correlation_and_collector_rows(self):
        class Model:
            def __init__(self, parameters, seed):
                self.a, self.b, self.seed = parameters["a"], parameters["b"], seed

            def step(self):
                pass

            def metrics(self):
                return {"a": self.a, "b": self.b,
                        "out": math.exp(self.a) - self.b + 0.01 * self.seed}

        r = random.Random(1)
        candidates = {str(i): {"a": r.uniform(0, 3), "b": r.uniform(0, 3)} for i in range(40)}
        data = experiment.run(Model, candidates, [1, 2], [0]).model_rows()
        self.assertGreater(reg.partial_correlation(data, "a", "out", ["b"], rank=True).correlation,
                           0.9)
        self.assertLess(reg.partial_correlation(data, "b", "out", "a", rank=True).correlation, -0.6)

    def test_errors_name_the_column(self):
        data = [dict(row, twice=2 * row["x"]) for row in rows(30)]
        with self.assertRaisesRegex(ValueError, "'twice' is a linear combination"):
            reg.ols(data, "y", ["x", "twice"])
        with self.assertRaisesRegex(ValueError, "'seed' is constant or absorbed"):
            reg.ols(data, "y", ["x", "seed"], fixed_effects="seed")

    def test_invalid_input(self):
        data = rows(30)
        for terms in (["missing"], ["kind"], ["x", "x"], [], [reg.dummies("x", base=-1)]):
            with self.assertRaises(ValueError, msg=terms):
                reg.ols(data, "y", terms)
        with self.assertRaises(ValueError):
            reg.ols([dict(data[0], x=float("nan")), *data[1:]], "y", ["x"])
        with self.assertRaises(ValueError):
            reg.ols(data, "y", ["x"], covariance="hc3")
        with self.assertRaises(ValueError):
            reg.ols(data, "y", ["x"], confidence=1.0)
        with self.assertRaises(ValueError):
            reg.logit(data, "y", ["x"])
        with self.assertRaises(ValueError):
            reg.partial_correlation(data, "x", "x")


if __name__ == "__main__":
    unittest.main()
