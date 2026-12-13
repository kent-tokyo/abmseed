import copy
import csv
import io
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

import abmseed
from tools.experiment import factorial_screening as f
from tools.experiment.digest import wrap


def axes():
    return {"density": [80, 60], "threshold": [60, 30]}


def config():
    return {
        "width": 8,
        "height": 8,
        "steps": 2,
        "metric": "same_neighbor_share",
        "seeds": [1, 2],
    }


class FactorialScreeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = f.design(axes())
        cls.record = f.run(cls.design, config())

    def test_design_and_direct_native_results(self):
        plan = f.check_design(self.design)
        self.assertEqual(
            plan["points"],
            [
                {"density": 80, "threshold": 60},
                {"density": 80, "threshold": 30},
                {"density": 60, "threshold": 60},
                {"density": 60, "threshold": 30},
            ],
        )
        value = f.check(self.record)
        self.assertEqual(value["simulations"], 8)
        for row in value["rows"]:
            point = row["point"]
            expected = [
                abmseed.Schelling(
                    8, 8, point["density"], point["threshold"], seed
                ).step(2)["same_neighbor_share"]
                for seed in (1, 2)
            ]
            self.assertEqual(row["values"], expected)
            self.assertAlmostEqual(row["mean"], sum(expected) / 2)
        self.assertEqual(f.run(self.design, config()), self.record)
        matrix = f.matrix(self.record)
        self.assertEqual(matrix["density"], [80, 60])
        self.assertEqual(matrix["threshold"], [60, 30])
        self.assertEqual(matrix["means"][1][0], f.cell(self.record, 60, 60)["mean"])

    def test_marginals_and_interaction_against_hand_calculation(self):
        design = f.design({"density": [0, 1], "threshold": [0, 1]})
        values = [10.0, 13.0, 12.0, 19.0]
        fake = {
            "design": design,
            "rows": [
                {"point": point, "mean": value, "values": [value]}
                for point, value in zip(f.check_design(design)["points"], values)
            ],
        }
        with patch.object(f, "check", return_value=fake):
            self.assertEqual(f.grand_mean(None), 13.5)
            self.assertEqual(
                [x["mean"] for x in f.marginal(None, "density")], [11.5, 15.5]
            )
            self.assertEqual(
                [x["mean"] for x in f.marginal(None, "threshold")], [11.0, 16.0]
            )
            self.assertEqual(
                [x["interaction"] for x in f.interactions(None)], [1.0, -1.0, -1.0, 1.0]
            )
            self.assertEqual(
                [x["mean"] for x in f.rank(None, "max", 4)["ranked"]],
                [19.0, 13.0, 12.0, 10.0],
            )

    def test_population_additive_and_stable_ties(self):
        record = f.run(self.design, {**config(), "metric": "population"})
        for row in f.interactions(record):
            self.assertEqual(row["interaction"], 0)
        ranked = f.rank(record, "max", 4)["ranked"]
        self.assertEqual(
            [row["point"] for row in ranked[:2]],
            [{"density": 80, "threshold": 60}, {"density": 80, "threshold": 30}],
        )
        self.assertEqual(len(f.missing(record)), 0)

    def test_contrast_bootstrap_and_reevaluation(self):
        a = {"density": 80, "threshold": 60}
        b = {"density": 60, "threshold": 30}
        comparison = f.contrast(self.record, a, b)
        self.assertEqual(comparison["complete"], 2)
        for row in comparison["pairs"]:
            self.assertAlmostEqual(
                row["difference"], row["treatment"] - row["baseline"]
            )
        interval = f.bootstrap(self.record, a, b, 9, 30, 0.9)
        self.assertEqual(interval, f.bootstrap(self.record, a, b, 9, 30, 0.9))
        self.assertLessEqual(interval["lower"], interval["upper"])
        alternate = f.reevaluate(self.record, [3, 4])
        self.assertEqual(
            f.check_reevaluation(alternate)["result"]["payload"]["config"]["seeds"],
            ["3", "4"],
        )
        for seeds in ([1, 3], [3, 3], [], [True]):
            with self.assertRaises(ValueError):
                f.reevaluate(self.record, seeds)
        for args in ((True, 3, 0.9), (1, True, 0.9), (1, 3, 1), (1, 3, float("nan"))):
            with self.assertRaises(ValueError):
                f.bootstrap(self.record, a, b, *args)

    def test_missing_and_validation(self):
        design = f.design({"density": [0, 80], "threshold": [30, 40]})
        record = f.run(design, config())
        self.assertEqual(len(f.missing(record)), 2)
        self.assertIsNone(f.grand_mean(record))
        self.assertTrue(all(x["interaction"] is None for x in f.interactions(record)))
        self.assertEqual(f.rank(record, "min", 4)["excluded"], 2)
        self.assertIsNone(f.marginal(record, "threshold")[0]["mean"])
        self.assertIsNotNone(f.marginal(record, "density")[1]["mean"])
        empty = {"density": 0, "threshold": 30}
        other = {"density": 80, "threshold": 30}
        self.assertEqual(f.contrast(record, empty, other)["complete"], 0)
        with self.assertRaises(ValueError):
            f.bootstrap(record, empty, other, 1, 10, 0.9)
        for bad in (
            {"density": [], "threshold": [1]},
            {"density": [True], "threshold": [1]},
            {"density": [1, 1], "threshold": [1]},
            {"density": [101], "threshold": [1]},
        ):
            with self.assertRaises(ValueError):
                f.design(bad)
        with self.assertRaises(ValueError):
            f.cell(self.record, True, 30)
        with self.assertRaises(ValueError):
            f.rank(self.record, "max", True)
        with self.assertRaises(ValueError):
            f.marginal(self.record, "bad")
        bad = copy.deepcopy(self.record)
        bad["payload"]["rows"][0]["mean"] = 0
        with self.assertRaises(ValueError):
            f.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            f.check(wrap(bad["payload"]))
        out = io.StringIO()
        with self.assertRaises(ValueError):
            f.write_results(bad, out)
        self.assertEqual(out.getvalue(), "")

    def test_csv_and_cli(self):
        for func, count in ((f.write_results, 8), (f.write_interactions, 4)):
            out = io.StringIO()
            func(self.record, out)
            self.assertEqual(
                len(list(csv.DictReader(io.StringIO(out.getvalue())))), count
            )
        out = io.StringIO()
        f.write_marginal(self.record, "density", out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 2)
        a = {"density": 80, "threshold": 60}
        b = {"density": 60, "threshold": 30}
        heldout = f.reevaluate(self.record, [3])
        calls = {
            "design": axes(),
            "check-design": self.design,
            "run": {"design": self.design, "config": config()},
            "check": self.record,
            "rows": self.record,
            "cell": {"record": self.record, **a},
            "matrix": self.record,
            "grand-mean": self.record,
            "marginal": {"record": self.record, "parameter": "density"},
            "interactions": self.record,
            "rank": {"record": self.record, "direction": "max", "limit": 3},
            "missing": self.record,
            "contrast": {"record": self.record, "baseline": a, "treatment": b},
            "bootstrap": {
                "record": self.record,
                "baseline": a,
                "treatment": b,
                "seed": 1,
                "resamples": 5,
                "confidence": 0.9,
            },
            "reevaluate": {"record": self.record, "seeds": [3]},
            "check-reevaluation": heldout,
            "results-csv": self.record,
            "interactions-csv": self.record,
            "marginal-csv": {"record": self.record, "parameter": "density"},
        }
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.factorial_screening",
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
