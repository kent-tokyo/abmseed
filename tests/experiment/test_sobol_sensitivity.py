import copy
import csv
import io
import json
import random
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import sobol_sensitivity as s
from tools.experiment.digest import wrap


def design_spec():
    return {
        "samples": 8,
        "seed": 77,
        "bounds": {"density": [50, 85], "threshold": [20, 70]},
    }


def config():
    return {
        "width": 8,
        "height": 8,
        "steps": 2,
        "metric": "same_neighbor_share",
        "seeds": [1, "2"],
    }


class SobolSensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = s.design(design_spec())
        cls.record = s.run(cls.design, config())

    def test_design_and_hybrids(self):
        plan = s.check_design(self.design)
        self.assertEqual(s.design(design_spec()), self.design)
        self.assertEqual(len(plan["pairs"]), 8)
        for row in plan["pairs"]:
            self.assertEqual(
                row["ab_density"],
                {"density": row["b"]["density"], "threshold": row["a"]["threshold"]},
            )
            self.assertEqual(
                row["ab_threshold"],
                {"density": row["a"]["density"], "threshold": row["b"]["threshold"]},
            )
            for role in row:
                self.assertTrue(50 <= row[role]["density"] <= 85)
                self.assertTrue(20 <= row[role]["threshold"] <= 70)
        bad = copy.deepcopy(self.design["payload"])
        bad["pairs"][0]["a"]["density"] = (
            50 if bad["pairs"][0]["a"]["density"] != 50 else 51
        )
        with self.assertRaises(ValueError):
            s.check_design(wrap(bad))

    def test_run_matches_direct_engine(self):
        result = s.check(self.record)
        plan = s.check_design(self.design)
        self.assertEqual(result["config"]["seeds"], ["1", "2"])
        points = set()
        for pair, output in zip(plan["pairs"], result["outputs"]):
            for role in ("a", "b", "ab_density", "ab_threshold"):
                point = pair[role]
                points.add((point["density"], point["threshold"]))
                direct = [
                    abmseed.Schelling(
                        8, 8, point["density"], point["threshold"], seed
                    ).step(2)["same_neighbor_share"]
                    for seed in (1, 2)
                ]
                self.assertEqual(output[role]["values"], direct)
                self.assertAlmostEqual(output[role]["mean"], sum(direct) / 2)
        self.assertEqual(result["unique_parameter_pairs"], len(points))
        self.assertEqual(result["simulations"], 2 * len(points))
        self.assertEqual(s.run(self.design, config()), self.record)

    def test_estimators_known_analytic_model(self):
        rng = random.Random(82)
        n = 40000
        a, b, x, y = [], [], [], []
        for _ in range(n):
            ax, ay, bx, by = [rng.random() for _ in range(4)]
            a.append(ax + 2 * ay)
            b.append(bx + 2 * by)
            x.append(bx + 2 * ay)
            y.append(ax + 2 * by)
        result = s.estimate(a, b, x, y)
        self.assertAlmostEqual(result["density"]["first"], 0.2, delta=0.03)
        self.assertAlmostEqual(result["density"]["total"], 0.2, delta=0.03)
        self.assertAlmostEqual(result["threshold"]["first"], 0.8, delta=0.03)
        self.assertAlmostEqual(result["threshold"]["total"], 0.8, delta=0.03)
        shifted = s.estimate(
            [1e16 + v for v in [0, 2, 4, 6]],
            [1e16 + v for v in [6, 4, 2, 0]],
            [1e16 + v for v in [6, 4, 2, 0]],
            [1e16 + v for v in [0, 2, 4, 6]],
        )
        plain = s.estimate([0, 2, 4, 6], [6, 4, 2, 0], [6, 4, 2, 0], [0, 2, 4, 6])
        self.assertEqual(shifted, plain)
        self.assertIsNone(
            s.estimate([1, 1], [1, 1], [1, 1], [1, 1])["density"]["first"]
        )
        for bad in (
            [[1], [2], [3], [4]],
            [[True, 1], [1, 2], [1, 2], [1, 2]],
            [[float("nan"), 1], [1, 2], [1, 2], [1, 2]],
        ):
            with self.assertRaises(ValueError):
                s.estimate(*bad)

    def test_interaction_analytic_model(self):
        rng = random.Random(42)
        a = []
        b = []
        x = []
        y = []
        for _ in range(40000):
            ax, ay, bx, by = [rng.random() for _ in range(4)]
            a.append(ax * ay)
            b.append(bx * by)
            x.append(bx * ay)
            y.append(ax * by)
        result = s.estimate(a, b, x, y)
        for name in ("density", "threshold"):
            self.assertAlmostEqual(result[name]["first"], 3 / 7, delta=0.03)
            self.assertAlmostEqual(result[name]["total"], 4 / 7, delta=0.03)

    def test_bootstrap_and_reevaluation(self):
        result = s.bootstrap(self.record, 9, 40, 0.9)
        self.assertEqual(result, s.bootstrap(self.record, 9, 40, 0.9))
        for name in ("density", "threshold"):
            for metric in ("first", "total"):
                interval = result["intervals"][name][metric]
                self.assertGreater(interval["valid"], 0)
                self.assertLessEqual(interval["lower"], interval["upper"])
        for bad in ((True, 3, 0.9), (1, True, 0.9), (1, 3, 1), (1, 3, float("nan"))):
            with self.assertRaises(ValueError):
                s.bootstrap(self.record, *bad)
        heldout = s.reevaluate(self.record, [3, "4"])
        self.assertEqual(
            s.check_reevaluation(heldout)["result"]["payload"]["config"]["seeds"],
            ["3", "4"],
        )
        for bad in ([1, 3], [3, 3], [], [True]):
            with self.assertRaises(ValueError):
                s.reevaluate(self.record, bad)

    def test_validation_zero_variance_and_missing(self):
        for bad in (
            {**design_spec(), "samples": True},
            {**design_spec(), "samples": 1},
            {**design_spec(), "bounds": {"density": [True, 2], "threshold": [0, 10]}},
            {**design_spec(), "seed": "01"},
        ):
            with self.assertRaises(ValueError):
                s.design(bad)
        for bad in (
            {**config(), "seeds": [1, "1"]},
            {**config(), "metric": "bad"},
            {**config(), "steps": True},
            {**config(), "width": 2},
        ):
            with self.assertRaises(ValueError):
                s.run(self.design, bad)
        fixed = s.design(
            {
                "samples": 4,
                "seed": 1,
                "bounds": {"density": [0, 0], "threshold": [0, 0]},
            }
        )
        with self.assertRaisesRegex(ValueError, "undefined"):
            s.run(fixed, config())
        constant = s.run(fixed, {**config(), "metric": "population"})
        self.assertIsNone(s.check(constant)["indices"]["density"]["first"])
        self.assertEqual(
            s.bootstrap(constant, 1, 5, 0.9)["intervals"]["density"]["first"]["valid"],
            0,
        )

    def test_integrity_csv_and_cli(self):
        bad = copy.deepcopy(self.record)
        bad["payload"]["outputs"][0]["a"]["mean"] = 0
        with self.assertRaises(ValueError):
            s.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            s.check(wrap(bad["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            s.write_samples(bad, output)
        self.assertEqual(output.getvalue(), "")
        output = io.StringIO()
        s.write_samples(self.record, output)
        self.assertEqual(
            len(list(csv.DictReader(io.StringIO(output.getvalue())))), 8 * 4 * 2
        )
        output = io.StringIO()
        s.write_indices(self.record, output)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output.getvalue())))), 2)
        heldout = s.reevaluate(self.record, [3])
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
            "indices-csv": self.record,
            "samples-csv": self.record,
        }
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.sobol_sensitivity",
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
