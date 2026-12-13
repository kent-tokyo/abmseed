import copy
import csv
import io
import json
import math
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import observed_calibration as c
from tools.experiment.digest import wrap


def spec():
    return {
        "width": 6,
        "height": 6,
        "seeds": [1, "2"],
        "candidates": [
            {"id": 7, "density": 80, "threshold": 30},
            {"id": 3, "density": 80, "threshold": 60},
        ],
        "observations": [
            {"tick": 2, "metric": "same_neighbor_share", "value": 0.6, "weight": 2},
            {"tick": 0, "metric": "population", "value": 28, "weight": 1},
            {"tick": 2, "metric": "unhappy_count", "value": 5, "weight": 3},
            {"tick": 5, "metric": "moves", "value": 1, "weight": 4},
        ],
    }


class ObservedCalibrationTests(unittest.TestCase):
    def test_observation_csv(self):
        text = (
            "tick,metric,value,weight\n0,population,28,1\n2,same_neighbor_share,0.6,2\n"
        )
        rows = c.read_observations(io.StringIO(text))
        self.assertEqual(
            rows[1],
            {"tick": 2, "metric": "same_neighbor_share", "value": 0.6, "weight": 2.0},
        )
        for text in (
            "tick,metric,value\n0,population,3\n",
            "tick,metric,value,weight\n00,moves,1,2\n",
            "tick,metric,value,weight\n0,moves,1,NaN\n",
            "tick,metric,value,weight\n0,moves,1,1,x\n",
            "tick,metric,value,weight\n0,moves,1\n",
            "tick,metric,value,weight\n",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                c.read_observations(io.StringIO(text))

    def test_full_evaluation_against_independent_engine(self):
        record = c.evaluate(spec())
        data = c.check(record)
        self.assertEqual(data["specification"]["seeds"], ["1", "2"])
        for result in data["results"]:
            candidate = result["candidate"]
            for row in result["rows"]:
                actual = []
                for seed in (1, 2):
                    model = abmseed.Schelling(
                        6, 6, candidate["density"], candidate["threshold"], seed
                    )
                    actual.append(model.step(row["tick"])[row["metric"]])
                self.assertEqual(row["predictions"], actual)
                self.assertAlmostEqual(row["mean"], sum(actual) / 2)
                self.assertAlmostEqual(row["residual"], sum(actual) / 2 - row["value"])
            residuals = [row["residual"] for row in result["rows"]]
            weights = [2, 1, 3, 4]
            self.assertAlmostEqual(
                result["score"]["weighted_mae"],
                sum(w * abs(e) for w, e in zip(weights, residuals)) / 10,
            )
            self.assertAlmostEqual(
                result["score"]["weighted_rmse"],
                math.sqrt(sum(w * e * e for w, e in zip(weights, residuals)) / 10),
            )
            self.assertAlmostEqual(
                result["score"]["weighted_bias"],
                sum(w * e for w, e in zip(weights, residuals)) / 10,
            )
        self.assertEqual(c.evaluate(spec()), record)
        ranked = c.rank(record)
        self.assertEqual(ranked["excluded"], 0)
        self.assertEqual(
            [r["score"]["weighted_mae"] for r in ranked["ranked"]],
            sorted(r["score"]["weighted_mae"] for r in ranked["ranked"]),
        )

    def test_holdout_and_tamper(self):
        record = c.evaluate(spec())
        holdout = c.holdout(record, [3, "4"])
        self.assertEqual(
            c.check_holdout(holdout)["evaluation"]["payload"]["specification"]["seeds"],
            ["3", "4"],
        )
        for seeds in ([1], [3, 3], ["03"], [True], []):
            with self.subTest(seeds=seeds), self.assertRaises(ValueError):
                c.holdout(record, seeds)
        tampered = copy.deepcopy(record)
        tampered["payload"]["results"][0]["rows"][0]["mean"] = 0.123
        with self.assertRaises(ValueError):
            c.check(tampered)
        with self.assertRaisesRegex(ValueError, "replay"):
            c.check(wrap(tampered["payload"]))
        corrupt = copy.deepcopy(holdout["payload"])
        corrupt["evaluation"]["payload"]["results"][0]["rows"][0]["mean"] = 0
        with self.assertRaises(ValueError):
            c.check_holdout(wrap(corrupt))

    def test_duplicate_targets_and_stable_tie_order(self):
        data = spec()
        data["candidates"] = [
            {"id": 8, "density": 50, "threshold": 40},
            {"id": 1, "density": 50, "threshold": 40},
        ]
        data["observations"] = [
            {"tick": 0, "metric": "population", "value": 10, "weight": 1},
            {"tick": 0, "metric": "population", "value": 20, "weight": 3},
        ]
        record = c.evaluate(data)
        result = c.check(record)["results"][0]
        self.assertEqual([r["residual"] for r in result["rows"]], [8, -2])
        self.assertEqual(result["score"]["weighted_mae"], 3.5)
        self.assertEqual(result["score"]["weighted_bias"], 0.5)
        self.assertEqual(
            [r["candidate"]["id"] for r in c.rank(record)["ranked"]], [8, 1]
        )

    def test_missing_share_excluded(self):
        data = spec()
        data["candidates"] = [{"id": 1, "density": 0, "threshold": 10}]
        record = c.evaluate(data)
        row = c.check(record)["results"][0]
        self.assertIsNone(row["rows"][0]["mean"])
        self.assertIsNone(row["score"])
        self.assertEqual(c.rank(record)["excluded"], 1)
        output = io.StringIO()
        c.write_scores(record, output)
        score = list(csv.DictReader(io.StringIO(output.getvalue())))[0]
        self.assertEqual(score["weighted_mae"], "")

    def test_validation(self):
        data = spec()
        cases = [
            ("seeds", [1, "1"]),
            ("seeds", ["01"]),
            ("seeds", [True]),
            ("seeds", [2**64]),
            ("seeds", []),
            ("width", True),
            ("height", 2),
            ("candidates", []),
            ("candidates", [{"id": True, "density": 50, "threshold": 50}]),
            ("candidates", [{"id": 1, "density": 101, "threshold": 0}]),
            ("candidates", [data["candidates"][0], data["candidates"][0]]),
            ("observations", []),
        ]
        for key, value in cases:
            bad = copy.deepcopy(data)
            bad[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                c.evaluate(bad)
        for key, value in [
            ("tick", True),
            ("tick", -1),
            ("tick", 2**32),
            ("metric", "invalid"),
            ("value", True),
            ("value", float("nan")),
            ("value", -1),
            ("value", 1.1),
            ("weight", 0),
            ("weight", 10**400),
        ]:
            bad = copy.deepcopy(data)
            bad["observations"][0][key] = value
            with self.subTest(key=key, value=str(value)[:10]), self.assertRaises(
                ValueError
            ):
                c.evaluate(bad)

    def test_extreme_weights_stay_finite(self):
        data = spec()
        data["observations"] = [
            {"tick": 0, "metric": "population", "value": 1e308, "weight": 1e308},
            {"tick": 0, "metric": "population", "value": 0, "weight": 1e-300},
        ]
        score = c.check(c.evaluate(data))["results"][0]["score"]
        self.assertTrue(all(math.isfinite(v) for v in score.values()))
        self.assertAlmostEqual(score["weighted_rmse"] / 1e308, 1.0)

    def test_cli_and_csv(self):
        record = c.evaluate(spec())
        data = {
            "import-csv": "tick,metric,value,weight\n0,population,28,1\n",
            "evaluate": json.dumps(spec()),
            "check": json.dumps(record),
            "rank": json.dumps(record),
            "holdout": json.dumps({"training": record, "seeds": [3]}),
            "check-holdout": json.dumps(c.holdout(record, [3])),
            "residuals-csv": json.dumps(record),
            "scores-csv": json.dumps(record),
        }
        for command, value in data.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.observed_calibration",
                        command,
                    ],
                    input=value,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                if command.endswith("-csv") and command != "import-csv":
                    self.assertGreater(
                        len(list(csv.DictReader(io.StringIO(proc.stdout)))), 0
                    )
                else:
                    json.loads(proc.stdout)
        bad = copy.deepcopy(record)
        bad["payload"]["results"][0]["rows"][0]["mean"] = 0
        output = io.StringIO()
        with self.assertRaises(ValueError):
            c.write_residuals(bad, output)
        self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
