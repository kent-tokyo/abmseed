import copy
import io
import unittest

import abmseed
from tools.experiment import (
    calibration_csv,
    calibration_score,
    holdout,
    holdout_interval,
    paired_series,
    rank_calibration,
    rank_pairs,
    rank_sensitivity,
)
from tools.experiment.validation import canonical_seeds


def holdout_data():
    def candidate(i, values):
        return {
            "index": i,
            "outcomes": [
                {"seed": str(n), "statistics": {"same_neighbor_share": v}}
                for n, v in enumerate(values)
            ],
        }

    return {
        "seeds": ["0", "1"],
        "candidates": [candidate(0, [0.2, 0.4]), candidate(1, [0.3, 0.5])],
    }


class InferenceInputHardening(unittest.TestCase):
    def test_bootstrap_duplicate_seed(self):
        data = holdout_data()
        data["seeds"][1] = "0"
        for candidate in data["candidates"]:
            candidate["outcomes"][1]["seed"] = "0"
        with self.assertRaisesRegex(ValueError, "distinct"):
            holdout_interval.interval(data, 0, 1, 7, 0.95, 50)

    def test_bootstrap_canonical_seed_and_order(self):
        for seed in ("00", "-1", "١", str(2**64), True, 1):
            data = holdout_data()
            data["seeds"][0] = seed
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                holdout_interval.interval(data, 0, 1, 7, 0.95, 10)
        data = holdout_data()
        data["candidates"][1]["outcomes"].reverse()
        with self.assertRaises(ValueError):
            holdout_interval.interval(data, 0, 1, 7, 0.95, 10)

    def test_bootstrap_rejects_boolean_candidate_identity(self):
        data = holdout_data()
        data["candidates"][1]["index"] = True
        with self.assertRaises(ValueError):
            holdout_interval.interval(data, 0, 1, 7, 0.95, 10)

    def test_bootstrap_large_numbers(self):
        data = holdout_data()
        with self.assertRaises(ValueError):
            holdout_interval.interval(data, 0, 1, 7, 10**400, 10)
        data["candidates"][1]["outcomes"][0]["statistics"]["same_neighbor_share"] = (
            10**400
        )
        with self.assertRaises(ValueError):
            holdout_interval.interval(data, 0, 1, 7, 0.95, 10)

    def test_sampling_rejects_invalid_interval_before_output(self):
        record = abmseed.create_record(4, 4, 80, [30, 40], 1, 2)
        for interval in (True, 1.5, 0, -1, 2**32):
            output = io.StringIO()
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                paired_series.write_series(record, interval, output)
            self.assertEqual(output.getvalue(), "")

    def test_rank_pairs_limit_and_large_delta(self):
        data = abmseed.compare(4, 4, 80, [30, 40], [1], 1)
        for limit in (True, 1.5, 0):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                rank_pairs.select(data, limit)
        data["pairs"][0]["delta"] = 10**400
        with self.assertRaises(ValueError):
            rank_pairs.select(data, 1)

    def test_calibration_large_observation_and_share(self):
        with self.assertRaises(ValueError):
            calibration_score.score({}, 10**400)
        evaluation = {
            "format_version": 1,
            "seeds": ["1"],
            "candidates": [
                {
                    "index": 0,
                    "parameters": {},
                    "outcomes": [
                        {"seed": "1", "statistics": {"same_neighbor_share": 10**400}}
                    ],
                }
            ],
        }
        with self.assertRaises(ValueError):
            calibration_score.score(evaluation, 0.5)

    def test_calibration_large_rank_score(self):
        data = {
            "scores": [{"index": 0, "mean_absolute_error": 10**400}],
            "evaluation": {"engine_version": "v"},
            "observed_share": 0.5,
        }
        with self.assertRaises(ValueError):
            rank_calibration.rank(data, 1)

    def test_sensitivity_large_score_and_parameter(self):
        row = {
            "parameters": {"density": 10**400, "threshold": 2},
            "mean_absolute_error": 0.5,
        }
        with self.assertRaises(ValueError):
            rank_sensitivity.summarize({"scores": [row]})
        row["parameters"]["density"] = 1
        row["mean_absolute_error"] = 10**400
        with self.assertRaises(ValueError):
            rank_sensitivity.summarize({"scores": [row]})

    def test_csv_rejects_boolean_indices_and_writes_nothing(self):
        params = {"density": 20, "threshold": 30}
        data = {
            "evaluation": {
                "candidates": [
                    {
                        "index": 0,
                        "parameters": params,
                        "point": {"density": 20.1, "threshold": 30.1},
                    }
                ]
            },
            "scores": [
                {
                    "index": 0,
                    "parameters": params,
                    "mean_absolute_error": 0.1,
                    "valid": 1,
                    "total": 1,
                }
            ],
        }
        for field in ("candidate", "score"):
            invalid = copy.deepcopy(data)
            target = (
                invalid["evaluation"]["candidates"][0]
                if field == "candidate"
                else invalid["scores"][0]
            )
            target["index"] = False
            output = io.StringIO()
            with self.subTest(field=field), self.assertRaises(ValueError):
                calibration_csv.write(invalid, output)
            self.assertEqual(output.getvalue(), "")

    def test_csv_rejects_invalid_values_without_partial_output(self):
        params = {"density": 20, "threshold": 30}
        base = {
            "evaluation": {
                "candidates": [
                    {
                        "index": 0,
                        "parameters": params,
                        "point": {"density": 20.1, "threshold": 30.1},
                    }
                ]
            },
            "scores": [
                {
                    "index": 0,
                    "parameters": params,
                    "mean_absolute_error": 0.1,
                    "valid": 1,
                    "total": 1,
                }
            ],
        }

        def update(data, kind, value):
            if kind == "sample":
                data["evaluation"]["candidates"][0]["point"]["density"] = value
            if kind == "parameter":
                data["evaluation"]["candidates"][0]["parameters"]["density"] = value
                data["scores"][0]["parameters"]["density"] = value
            if kind in ("valid", "total", "mean_absolute_error"):
                data["scores"][0][kind] = value

        for kind, value in [
            ("sample", "=1+1"),
            ("sample", 10**400),
            ("sample", -1),
            ("parameter", True),
            ("parameter", 21),
            ("valid", True),
            ("valid", -1),
            ("valid", 2),
            ("total", 0),
            ("total", True),
            ("mean_absolute_error", None),
            ("mean_absolute_error", float("nan")),
            ("mean_absolute_error", 10**400),
            ("mean_absolute_error", 1.1),
        ]:
            data = copy.deepcopy(base)
            update(data, kind, value)
            out = io.StringIO()
            with self.subTest(kind=kind, value=str(value)[:12]), self.assertRaises(
                ValueError
            ):
                calibration_csv.write(data, out)
            self.assertEqual(out.getvalue(), "")
        data = copy.deepcopy(base)
        data["scores"][0]["valid"] = 0
        with self.assertRaises(ValueError):
            calibration_csv.write(data, io.StringIO())
        data["scores"][0]["mean_absolute_error"] = None
        calibration_csv.write(data, io.StringIO())

    def test_unique_seeds_optional_for_compatibility(self):
        self.assertEqual(canonical_seeds(["1", "1"]), ["1", "1"])
        with self.assertRaises(ValueError):
            canonical_seeds(["1", "1"], unique=True)
        self.assertEqual(
            canonical_seeds([str(2**64 - 1)], unique=True), [str(2**64 - 1)]
        )


if __name__ == "__main__":
    unittest.main()
