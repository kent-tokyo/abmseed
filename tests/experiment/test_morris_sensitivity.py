import copy
import csv
import io
import json
import math
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import morris_sensitivity as m
from tools.experiment.digest import wrap


def design_spec():
    return {
        "trajectories": 8,
        "levels": 4,
        "seed": 17,
        "bounds": {"density": [60, 90], "threshold": [0, 99]},
    }


def config():
    return {
        "width": 8,
        "height": 8,
        "steps": 2,
        "metric": "same_neighbor_share",
        "seeds": [1, 2],
    }


class MorrisSensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = m.design(design_spec())
        cls.record = m.run(cls.design, config())

    def test_design_steps_and_reproducibility(self):
        value = m.check_design(self.design)
        self.assertEqual(m.design(design_spec()), self.design)
        self.assertEqual(len(value["trajectories"]), 8)
        for trajectory in value["trajectories"]:
            self.assertEqual(set(trajectory["changes"]), {"density", "threshold"})
            self.assertEqual(len(trajectory["points"]), 3)
            for i, name in enumerate(trajectory["changes"]):
                before, after = trajectory["points"][i : i + 2]
                self.assertEqual({k for k in before if before[k] != after[k]}, {name})
                self.assertEqual(
                    abs(after[name] - before[name]) * 3,
                    2
                    * (
                        design_spec()["bounds"][name][1]
                        - design_spec()["bounds"][name][0]
                    ),
                )
            for point in trajectory["points"]:
                for name in ("density", "threshold"):
                    lo, hi = design_spec()["bounds"][name]
                    self.assertTrue(lo <= point[name] <= hi)
                    self.assertEqual((point[name] - lo) % ((hi - lo) // 3), 0)
        bad = copy.deepcopy(self.design["payload"])
        bad["trajectories"][0]["points"][0]["density"] = 10
        with self.assertRaisesRegex(ValueError, "replay"):
            m.check_design(wrap(bad))

    def test_effects_against_analytic_models(self):
        plan = m.check_design(self.design)
        bounds = plan["specification"]["bounds"]

        def scaled(point, name):
            lo, hi = bounds[name]
            return (point[name] - lo) / (hi - lo)

        linear = [
            [
                2 * scaled(point, "density") - 3 * scaled(point, "threshold")
                for point in traj["points"]
            ]
            for traj in plan["trajectories"]
        ]
        effects = m.effects(self.design, linear)
        for value in effects["density"]:
            self.assertAlmostEqual(value, 2)
        for value in effects["threshold"]:
            self.assertAlmostEqual(value, -3)
        summary = m.summarize(effects)
        self.assertAlmostEqual(summary["density"]["mu_star"], 2)
        self.assertAlmostEqual(summary["threshold"]["mu"], -3)
        self.assertAlmostEqual(summary["threshold"]["sigma"], 0)
        interaction = [
            [
                scaled(point, "density") * scaled(point, "threshold")
                for point in traj["points"]
            ]
            for traj in plan["trajectories"]
        ]
        effects = m.effects(self.design, interaction)
        for traj, effect in zip(plan["trajectories"], effects["density"]):
            i = traj["changes"].index("density")
            self.assertAlmostEqual(effect, scaled(traj["points"][i], "threshold"))
        for traj, effect in zip(plan["trajectories"], effects["threshold"]):
            i = traj["changes"].index("threshold")
            self.assertAlmostEqual(effect, scaled(traj["points"][i], "density"))

    def test_native_model_predictions_and_cache(self):
        value = m.check(self.record)
        plan = m.check_design(self.design)
        points = set()
        for trajectory, outputs in zip(plan["trajectories"], value["outputs"]):
            for point, row in zip(trajectory["points"], outputs):
                points.add((point["density"], point["threshold"]))
                expected = [
                    abmseed.Schelling(
                        8, 8, point["density"], point["threshold"], seed
                    ).step(2)["same_neighbor_share"]
                    for seed in (1, 2)
                ]
                self.assertEqual(row["values"], expected)
                self.assertAlmostEqual(row["mean"], sum(expected) / 2)
        self.assertEqual(value["unique_parameter_pairs"], len(points))
        self.assertEqual(value["simulations"], len(points) * 2)
        self.assertEqual(m.run(self.design, config()), self.record)

    def test_bootstrap_and_disjoint_seed_reevaluation(self):
        bounds = m.bootstrap(self.record, 8, 40, 0.9)
        self.assertEqual(bounds, m.bootstrap(self.record, 8, 40, 0.9))
        for interval in bounds["mu_star_intervals"].values():
            self.assertLessEqual(interval["lower"], interval["upper"])
        heldout = m.reevaluate(self.record, [3, 4])
        self.assertEqual(
            m.check_reevaluation(heldout)["result"]["payload"]["config"]["seeds"],
            ["3", "4"],
        )
        for seeds in ([1, 3], [3, 3], [], [True]):
            with self.assertRaises(ValueError):
                m.reevaluate(self.record, seeds)
        for args in ((True, 2, 0.9), (1, True, 0.9), (1, 2, 1), (1, 2, float("nan"))):
            with self.assertRaises(ValueError):
                m.bootstrap(self.record, *args)

    def test_validation_and_missing_results(self):
        for key, value in [
            ("trajectories", 1),
            ("trajectories", True),
            ("levels", 3),
            ("levels", 5),
            ("levels", True),
            ("seed", "01"),
            ("bounds", {"density": [0, 100], "threshold": [0, 99]}),
        ]:
            bad = copy.deepcopy(design_spec())
            bad[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                m.design(bad)
        for bad in (
            {**config(), "seeds": [1, "1"]},
            {**config(), "metric": "bad"},
            {**config(), "steps": True},
        ):
            with self.assertRaises(ValueError):
                m.run(self.design, bad)
        for responses in (
            [],
            [[1, 2]] * 8,
            [[True, 1, 2]] * 8,
            [[float("nan"), 1, 2]] * 8,
        ):
            with self.assertRaises(ValueError):
                m.effects(self.design, responses)
        zero = m.design(
            {
                "trajectories": 2,
                "levels": 4,
                "seed": 1,
                "bounds": {"density": [0, 3], "threshold": [0, 3]},
            }
        )
        with self.assertRaisesRegex(ValueError, "undefined"):
            m.run(zero, {**config(), "width": 3, "height": 3})
        constant = m.run(zero, {**config(), "metric": "moves", "steps": 0})
        self.assertEqual(
            m.check(constant)["summary"]["density"],
            {"mu": 0.0, "mu_star": 0.0, "sigma": 0.0},
        )

    def test_integrity_csv_cli(self):
        bad = copy.deepcopy(self.record)
        bad["payload"]["outputs"][0][0]["mean"] = 0
        with self.assertRaises(ValueError):
            m.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            m.check(wrap(bad["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            m.write_samples(bad, output)
        self.assertEqual(output.getvalue(), "")
        for func, arg, count in [
            (m.write_design, self.design, 24),
            (m.write_samples, self.record, 48),
            (m.write_effects, self.record, 16),
            (m.write_summary, self.record, 2),
        ]:
            output = io.StringIO()
            func(arg, output)
            self.assertEqual(
                len(list(csv.DictReader(io.StringIO(output.getvalue())))), count
            )
        heldout = m.reevaluate(self.record, [3])
        calls = {
            "design": design_spec(),
            "check-design": self.design,
            "run": {"design": self.design, "config": config()},
            "check": self.record,
            "bootstrap": {
                "run": self.record,
                "seed": 1,
                "resamples": 5,
                "confidence": 0.9,
            },
            "reevaluate": {"run": self.record, "seeds": [3]},
            "check-reevaluation": heldout,
            "design-csv": self.design,
            "samples-csv": self.record,
            "effects-csv": self.record,
            "summary-csv": self.record,
        }
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.morris_sensitivity",
                        command,
                    ],
                    input=json.dumps(data),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                if command.endswith("csv"):
                    self.assertTrue(list(csv.DictReader(io.StringIO(proc.stdout))))
                else:
                    json.loads(proc.stdout)


if __name__ == "__main__":
    unittest.main()
