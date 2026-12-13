import copy
import csv
import io
import json
import math
import subprocess
import sys
import unittest
from unittest.mock import patch

import abmseed
from tools.experiment import bayesian_calibration as b
from tools.experiment.digest import wrap


def spec():
    return {
        "axes": {"density": [60, 80, 90], "threshold": [20, 50]},
        "config": {"width": 8, "height": 8, "steps": 2, "seeds": [1, 2]},
        "target": 0.6,
        "initial": [{"density": 60, "threshold": 20}, {"density": 90, "threshold": 50}],
        "budget": 4,
        "length_scale": 0.3,
        "noise": 1e-6,
        "exploration": 0.01,
    }


class BayesianCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = b.run(spec())

    def test_gaussian_process_and_expected_improvement(self):
        p = {"density": 0, "threshold": 0}
        q = {"density": 100, "threshold": 0}
        observations = [{"point": p, "score": 0.2}, {"point": q, "score": 0.8}]
        fit = b._fit(observations, 1.0, 0.1)
        mean, std = b._predict(fit, p)
        k = math.exp(-0.5)
        alpha = 0.3 / (1.1 - k)
        self.assertAlmostEqual(mean, 0.5 - alpha + k * alpha)
        inverse = (1.1 * (1 + k * k) - 2 * k * k) / (1.1 * 1.1 - k * k)
        self.assertAlmostEqual(std, math.sqrt(1 - inverse))
        self.assertAlmostEqual(
            b.expected_improvement(0.5, 0.2, 0.4, 0),
            0.2 * math.exp(-0.125) / math.sqrt(2 * math.pi)
            - 0.1 * 0.5 * math.erfc(0.5 / math.sqrt(2)),
        )
        self.assertEqual(b.expected_improvement(0.2, 0, 0.4, 0), 0.2)
        self.assertEqual(b.expected_improvement(0.5, 0, 0.4, 0), 0)
        with self.assertRaises(ValueError):
            b.expected_improvement(0, -1, 0, 0)

    def test_model_evaluations_and_determinism(self):
        value = b.check(self.record)
        self.assertEqual(b.run(spec()), self.record)
        self.assertEqual(
            [r["reason"] for r in value["history"][:2]], ["initial", "initial"]
        )
        self.assertTrue(
            all(r["reason"] == "expected_improvement" for r in value["history"][2:])
        )
        self.assertEqual(
            len(
                {
                    (r["point"]["density"], r["point"]["threshold"])
                    for r in value["history"]
                }
            ),
            4,
        )
        for row in value["history"]:
            point = row["point"]
            expected = [
                abmseed.Schelling(
                    8, 8, point["density"], point["threshold"], seed
                ).step(2)["same_neighbor_share"]
                for seed in (1, 2)
            ]
            self.assertEqual(row["values"], expected)
            self.assertAlmostEqual(
                row["score"], sum(abs(v - 0.6) for v in expected) / 2
            )
        self.assertEqual(
            b.best(self.record)["score"], min(r["score"] for r in value["history"])
        )
        self.assertEqual(len(b.ranking(self.record)["ranked"]), 4)
        prediction = b.predict(self.record, {"density": 80, "threshold": 20})
        self.assertGreaterEqual(prediction["std"], 0)
        self.assertGreaterEqual(prediction["expected_improvement"], 0)

    def test_ties_and_undefined_fallback(self):
        data = spec()
        data["axes"] = {"density": [0, 100], "threshold": [0, 100]}
        data["initial"] = [{"density": 0, "threshold": 0}]
        data["budget"] = 4
        with patch.object(
            b, "_score", return_value={"values": [0.5, 0.5], "mean": 0.5, "score": 0.1}
        ):
            result = b.run(data)["payload"]["history"]
        self.assertEqual(result[1]["point"], {"density": 100, "threshold": 100})
        self.assertEqual(result[2]["point"], {"density": 0, "threshold": 100})
        data["axes"] = {"density": [0], "threshold": [0, 100]}
        data["initial"] = []
        data["budget"] = 2
        record = b.run(data)
        value = b.check(record)
        self.assertEqual(
            [r["reason"] for r in value["history"]], ["fallback", "fallback"]
        )
        self.assertEqual(value["stop_reason"], "exhausted")
        self.assertIsNone(b.best(record))
        self.assertEqual(len(b.undefined(record)), 2)
        with self.assertRaises(ValueError):
            b.predict(record, {"density": 0, "threshold": 0})
        with self.assertRaises(ValueError):
            b.holdout(record, [3])

    def test_extension_and_holdout(self):
        extended = b.extend(self.record, 6)
        value = b.check_extension(extended)
        self.assertEqual(
            value["result"]["payload"]["history"][:4], b.history(self.record)
        )
        self.assertEqual(value["result"]["payload"]["stop_reason"], "exhausted")
        holdout = b.holdout(self.record, [3, 4])
        result = b.check_holdout(holdout)
        point = b.best(self.record)["point"]
        expected = [
            abmseed.Schelling(8, 8, point["density"], point["threshold"], seed).step(2)[
                "same_neighbor_share"
            ]
            for seed in (3, 4)
        ]
        self.assertEqual(result["values"], expected)
        for seeds in ([1, 3], [3, 3], [], [True]):
            with self.assertRaises(ValueError):
                b.holdout(self.record, seeds)
        for budget in (True, 4, 7):
            with self.assertRaises(ValueError):
                b.extend(self.record, budget)

    def test_input_and_integrity(self):
        for key, value in [
            ("budget", True),
            ("budget", 0),
            ("budget", 7),
            ("length_scale", 0),
            ("length_scale", float("nan")),
            ("noise", 0),
            ("exploration", -1),
            ("target", 1.1),
            ("initial", [{"density": 1, "threshold": 1}]),
        ]:
            bad = copy.deepcopy(spec())
            bad[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                b.run(bad)
        data = spec()
        data["initial"] *= 2
        with self.assertRaises(ValueError):
            b.run(data)
        data = spec()
        data["config"]["seeds"] = [1, "1"]
        with self.assertRaises(ValueError):
            b.run(data)
        data = spec()
        data["axes"]["density"] = [True]
        with self.assertRaises(ValueError):
            b.run(data)
        with self.assertRaises(ValueError):
            b.predict(self.record, {"density": 1, "threshold": 2})
        bad = copy.deepcopy(self.record)
        bad["payload"]["history"][0]["score"] = 0.99
        with self.assertRaises(ValueError):
            b.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            b.check(wrap(bad["payload"]))
        out = io.StringIO()
        with self.assertRaises(ValueError):
            b.write_history(bad, out)
        self.assertEqual(out.getvalue(), "")

    def test_conditioning_at_nearby_points(self):
        data = spec()
        data["axes"] = {"density": list(range(20, 60)), "threshold": [40]}
        data["initial"] = [{"density": i, "threshold": 40} for i in range(20, 60)]
        data["budget"] = 40
        data["noise"] = 1e-12
        data["length_scale"] = 10.0
        with patch.object(
            b, "_score", return_value={"values": [0.5, 0.5], "mean": 0.5, "score": 0.1}
        ):
            value = b.run(data)["payload"]
        fit = b._fit_history(value["history"], value["specification"])
        self.assertTrue(
            all(
                math.isfinite(v)
                for v in b._predict(fit, {"density": 20, "threshold": 40})
            )
        )

    def test_csv_and_cli(self):
        for method, count in ((b.write_history, 4), (b.write_seed_results, 8)):
            out = io.StringIO()
            method(self.record, out)
            self.assertEqual(
                len(list(csv.DictReader(io.StringIO(out.getvalue())))), count
            )
        extension = b.extend(self.record, 5)
        holdout = b.holdout(self.record, [3])
        calls = {
            "run": spec(),
            "check": self.record,
            "best": self.record,
            "ranking": self.record,
            "history": self.record,
            "undefined": self.record,
            "predict": {
                "record": self.record,
                "point": {"density": 80, "threshold": 20},
            },
            "extend": {"record": self.record, "budget": 5},
            "check-extension": extension,
            "holdout": {"record": self.record, "seeds": [3]},
            "check-holdout": holdout,
            "history-csv": self.record,
            "seeds-csv": self.record,
        }
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.bayesian_calibration",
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
