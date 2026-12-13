import copy
import csv
import io
import json
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import rolling_validation as r
from tools.experiment.digest import wrap


def request():
    return {
        "specification": {
            "width": 6,
            "height": 6,
            "seeds": [1, 2],
            "candidates": [
                {"id": 5, "density": 50, "threshold": 30},
                {"id": 8, "density": 80, "threshold": 30},
            ],
            "observations": [
                {"tick": 0, "metric": "population", "value": 18, "weight": 1},
                {"tick": 2, "metric": "population", "value": 28, "weight": 3},
                {"tick": 4, "metric": "population", "value": 28, "weight": 1},
                {"tick": 4, "metric": "population", "value": 27, "weight": 2},
                {"tick": 8, "metric": "population", "value": 25, "weight": 1},
            ],
        },
        "windows": [{"start": 1, "end": 3}, {"start": 3, "end": 5}],
        "validation_seeds": [3, 4],
    }


class RollingValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = r.run(request())

    def test_temporal_split_and_selection(self):
        plan = r.plan(request())
        self.assertEqual(plan[0]["training_indices"], [0])
        self.assertEqual(plan[0]["validation_indices"], [1])
        self.assertEqual(plan[0]["excluded_indices"], [2, 3, 4])
        self.assertEqual(plan[1]["training_indices"], [0, 1])
        self.assertEqual(plan[1]["validation_indices"], [2, 3])
        value = r.check(self.record)
        self.assertEqual([f["selected"]["id"] for f in value["folds"]], [5, 8])
        self.assertEqual(
            value["folds"][0]["validation"]["payload"]["specification"]["seeds"],
            ["3", "4"],
        )
        self.assertEqual(
            [row["source_index"] for row in r.validation_rows(self.record)], [1, 2, 3]
        )
        self.assertEqual(
            r.fold_scores(self.record)[0]["validation_score"]["weighted_mae"], 10
        )
        self.assertEqual(r.overall_score(self.record)["score"]["weighted_mae"], 32 / 6)
        self.assertEqual(len(r.metric_scores(self.record)), 1)
        self.assertEqual(len(r.validation_at(self.record, 4)), 2)
        self.assertEqual(len(r.metric_rows(self.record, "population")), 3)
        self.assertEqual(len(r.training_rows(self.record, 1)), 2)
        self.assertEqual(
            r.training_ranking(self.record, 0)["ranked"][0]["candidate"]["id"], 5
        )
        self.assertEqual(r.largest_residuals(self.record, 1)[0]["source_index"], 1)
        self.assertEqual(r.missing(self.record), [])
        self.assertEqual(len(r.selections(self.record)), 2)

    def test_future_observation_cannot_change_earlier_training(self):
        changed = request()
        changed["specification"]["observations"][1]["value"] = 0
        updated = r.run(changed)
        before = r.fold(self.record, 0)
        after = r.fold(updated, 0)
        self.assertEqual(before["training"], after["training"])
        self.assertEqual(before["ranking"], after["ranking"])
        self.assertEqual(before["selected"], after["selected"])
        self.assertNotEqual(before["validation"], after["validation"])

    def test_seed_predictions_direct(self):
        for item in r.folds(self.record):
            candidate = item["selected"]
            for row in item["validation"]["payload"]["results"][0]["rows"]:
                expected = [
                    abmseed.Schelling(
                        6, 6, candidate["density"], candidate["threshold"], seed
                    ).step(row["tick"])[row["metric"]]
                    for seed in (3, 4)
                ]
                self.assertEqual(row["predictions"], expected)

    def test_undefined_validation_is_preserved(self):
        data = request()
        data["specification"]["candidates"] = [{"id": 1, "density": 0, "threshold": 10}]
        data["specification"]["observations"] = [
            {"tick": 0, "metric": "population", "value": 0, "weight": 1},
            {"tick": 1, "metric": "same_neighbor_share", "value": 0.5, "weight": 1},
        ]
        data["windows"] = [{"start": 1, "end": 2}]
        record = r.run(data)
        self.assertEqual(len(r.missing(record)), 1)
        self.assertIsNone(r.overall_score(record)["score"])
        self.assertIsNone(r.metric_scores(record)[0]["score"])
        self.assertIsNone(r.fold_scores(record)[0]["validation_score"])
        data["specification"]["observations"][0]["metric"] = "same_neighbor_share"
        with self.assertRaisesRegex(ValueError, "no valid training candidate"):
            r.run(data)

    def test_validation_and_tampering(self):
        for windows in (
            [],
            [{"start": 0, "end": 2}],
            [{"start": 2, "end": 2}],
            [{"start": True, "end": 3}],
            [{"start": 1, "end": 4}, {"start": 3, "end": 5}],
            [{"start": 1, "end": 2}],
            [{"start": 9, "end": 10}],
        ):
            data = request()
            data["windows"] = windows
            with self.subTest(windows=windows), self.assertRaises(ValueError):
                r.run(data)
        for seeds in ([], [1], [3, 3], [True], ["03"]):
            data = request()
            data["validation_seeds"] = seeds
            with self.subTest(seeds=seeds), self.assertRaises(ValueError):
                r.run(data)
        for index in (True, -1, 2):
            with self.assertRaises(ValueError):
                r.fold(self.record, index)
        with self.assertRaises(ValueError):
            r.largest_residuals(self.record, True)
        with self.assertRaises(ValueError):
            r.metric_rows(self.record, "bad")
        bad = copy.deepcopy(self.record)
        bad["payload"]["folds"][0]["selected"]["id"] = 8
        with self.assertRaises(ValueError):
            r.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            r.check(wrap(bad["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            r.write_folds(bad, output)
        self.assertEqual(output.getvalue(), "")

    def test_prediction_export_tracks_validation_rows_and_seeds(self):
        rows = r.validation_rows(self.record)
        out = io.StringIO(newline="")
        r.write_predictions(self.record, out)
        exported = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual(len(exported), len(rows) * 2)
        for row, pair in zip(rows, zip(exported[::2], exported[1::2])):
            self.assertEqual([value["seed"] for value in pair], ["3", "4"])
            self.assertEqual([int(value["source_index"]) for value in pair], [row["source_index"]] * 2)
            self.assertEqual([float(value["prediction"]) for value in pair], row["predictions"])
        score = r.overall_score(self.record)
        self.assertEqual(score["observations"], len(rows))
        self.assertEqual(score["defined"], sum(row["residual"] is not None for row in rows))

    def test_csv_and_all_cli(self):
        out = io.StringIO()
        r.write_residuals(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 3)
        out = io.StringIO()
        r.write_folds(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 2)
        out = io.StringIO()
        r.write_predictions(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 6)
        single = (
            "check",
            "folds",
            "selections",
            "validation-rows",
            "fold-scores",
            "overall",
            "metric-scores",
            "missing",
            "source",
        )
        calls = {cmd: self.record for cmd in single}
        calls.update(
            {
                "plan": request(),
                "run": request(),
                "fold": {"record": self.record, "fold": 0},
                "training-ranking": {"record": self.record, "fold": 0},
                "training-rows": {"record": self.record, "fold": 0},
                "largest": {"record": self.record, "limit": 2},
                "at-tick": {"record": self.record, "tick": 4},
                "metric": {"record": self.record, "metric": "population"},
                "residuals-csv": self.record,
                "folds-csv": self.record,
                "predictions-csv": self.record,
            }
        )
        self.assertGreaterEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.rolling_validation",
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
