import copy
import csv
import io
import json
import subprocess
import sys
import unittest

from tools.experiment import holdout_diagnostics as d


def sample():
    def candidate(i, values):
        return {
            "index": i,
            "outcomes": [
                {"seed": str(s), "statistics": {"same_neighbor_share": v}}
                for s, v in enumerate(values)
            ],
        }

    return {
        "seeds": ["0", "1", "2", "3", "4"],
        "candidates": [
            candidate(2, [0.1, 0.2, 0.5, None, None]),
            candidate(7, [0.3, 0.1, 0.5, 0.2, None]),
        ],
    }


class HoldoutDiagnosticsTests(unittest.TestCase):
    def test_paired_statistics(self):
        result = d.report(sample(), 2, 7)
        self.assertEqual(
            (result["total"], result["valid_pairs"], result["excluded_pairs"]),
            (5, 3, 2),
        )
        self.assertEqual(
            (
                result["baseline_missing"],
                result["treatment_missing"],
                result["both_missing"],
            ),
            (2, 1, 1),
        )
        self.assertAlmostEqual(result["baseline_mean"], 0.8 / 3)
        self.assertAlmostEqual(result["treatment_mean"], 0.9 / 3)
        self.assertAlmostEqual(result["mean_difference"], 0.1 / 3)
        self.assertAlmostEqual(result["median_difference"], 0)
        self.assertAlmostEqual(result["minimum_difference"], -0.1)
        self.assertAlmostEqual(result["maximum_difference"], 0.2)
        self.assertAlmostEqual(result["first_quartile_difference"], -0.05)
        self.assertAlmostEqual(result["third_quartile_difference"], 0.1)
        self.assertAlmostEqual(result["difference_sample_stddev"], (7 / 300) ** 0.5)
        self.assertAlmostEqual(result["difference_standard_error"], (7 / 900) ** 0.5)
        self.assertAlmostEqual(result["difference_median_absolute_deviation"], 0.1)
        self.assertAlmostEqual(result["mean_absolute_difference"], 0.1)
        self.assertAlmostEqual(result["root_mean_square_difference"], (0.05 / 3) ** 0.5)
        self.assertEqual(
            (result["treatment_higher"], result["treatment_lower"], result["equal"]),
            (1, 1, 1),
        )
        self.assertAlmostEqual(result["higher_fraction"], 1 / 3)
        self.assertAlmostEqual(result["paired_correlation"], 0.7205766921228921)

    def test_reversal(self):
        forward, reverse = d.report(sample(), 2, 7), d.report(sample(), 7, 2)
        self.assertAlmostEqual(forward["mean_difference"], -reverse["mean_difference"])
        self.assertAlmostEqual(
            forward["first_quartile_difference"], -reverse["third_quartile_difference"]
        )
        self.assertEqual(forward["treatment_higher"], reverse["treatment_lower"])
        self.assertEqual(
            forward["root_mean_square_difference"],
            reverse["root_mean_square_difference"],
        )

    def test_all_missing(self):
        data = sample()
        for candidate in data["candidates"]:
            for row in candidate["outcomes"]:
                row["statistics"]["same_neighbor_share"] = None
        result = d.report(data, 2, 7)
        self.assertEqual(result["valid_pairs"], 0)
        for key in (
            "mean_difference",
            "median_difference",
            "minimum_difference",
            "maximum_difference",
            "first_quartile_difference",
            "third_quartile_difference",
            "difference_sample_stddev",
            "difference_standard_error",
            "paired_correlation",
            "higher_fraction",
        ):
            self.assertIsNone(result[key])

    def test_single_pair_and_constants(self):
        data = sample()
        data["seeds"] = ["0"]
        for c in data["candidates"]:
            c["outcomes"] = c["outcomes"][:1]
        result = d.report(data, 2, 7)
        self.assertIsNone(result["difference_sample_stddev"])
        self.assertIsNone(result["difference_standard_error"])
        self.assertIsNone(result["paired_correlation"])
        self.assertAlmostEqual(result["first_quartile_difference"], 0.2)
        constant = d.report(sample(), 2, 2)
        self.assertAlmostEqual(constant["paired_correlation"], 1.0)
        self.assertEqual(constant["equal"], 3)

    def test_subnormal_and_constant_correlation(self):
        data = sample()
        tiny = 5e-324
        for index, values in enumerate(
            ([0.0, tiny, 2 * tiny, None, None], [0.0, tiny, 2 * tiny, None, None])
        ):
            for row, value in zip(data["candidates"][index]["outcomes"], values):
                row["statistics"]["same_neighbor_share"] = value
        self.assertAlmostEqual(d.report(data, 2, 7)["paired_correlation"], 1.0)
        for row in data["candidates"][0]["outcomes"]:
            row["statistics"]["same_neighbor_share"] = 0.5
        self.assertIsNone(d.report(data, 2, 7)["paired_correlation"])

    def test_reject_seed_ambiguity(self):
        for seed in ("00", "-1", "١", str(2**64), 1, True):
            data = sample()
            data["seeds"][0] = seed
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                d.report(data, 2, 7)
        data = sample()
        data["seeds"][1] = "0"
        with self.assertRaises(ValueError):
            d.report(data, 2, 7)

    def test_reject_unmatched_pairs(self):
        data = sample()
        data["candidates"][1]["outcomes"].reverse()
        with self.assertRaises(ValueError):
            d.report(data, 2, 7)
        data = sample()
        data["candidates"][1]["outcomes"].pop()
        with self.assertRaises(ValueError):
            d.report(data, 2, 7)

    def test_reject_invalid_share(self):
        for value in (-0.1, 1.1, float("nan"), float("inf"), True, "0.1", 10**400):
            data = sample()
            data["candidates"][0]["outcomes"][0]["statistics"][
                "same_neighbor_share"
            ] = value
            with self.subTest(value=str(value)[:10]), self.assertRaises(ValueError):
                d.report(data, 2, 7)

    def test_invalid_candidates(self):
        for a, b in [(True, 7), (-1, 7), (2, 999)]:
            with self.assertRaises(ValueError):
                d.report(sample(), a, b)
        data = sample()
        data["candidates"].append(copy.deepcopy(data["candidates"][0]))
        with self.assertRaises(ValueError):
            d.report(data, 2, 7)
        data = sample()
        data["candidates"][0]["outcomes"][0]["statistics"] = None
        with self.assertRaises(ValueError):
            d.report(data, 2, 7)

    def test_csv_preserves_order_and_missing(self):
        output = io.StringIO()
        d.write_rows(sample(), 2, 7, output)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual([r["seed"] for r in rows], ["0", "1", "2", "3", "4"])
        self.assertEqual(rows[3]["baseline"], "")
        self.assertEqual(rows[3]["difference"], "")
        self.assertAlmostEqual(float(rows[0]["difference"]), 0.2)

    def test_cli_and_nonfinite_json(self):
        spec = {"holdout": sample(), "baseline_index": 2, "treatment_index": 7}
        cmd = [sys.executable, "-m", "tools.experiment.holdout_diagnostics"]
        proc = subprocess.run(
            cmd + ["report"],
            input=json.dumps(spec),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout), d.report(sample(), 2, 7))
        proc = subprocess.run(
            cmd + ["csv"],
            input=json.dumps(spec),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(len(list(csv.DictReader(io.StringIO(proc.stdout)))), 5)
        proc = subprocess.run(
            cmd + ["report"], input='{"holdout":NaN}', text=True, capture_output=True
        )
        self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
