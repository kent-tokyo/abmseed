import copy
import csv
import io
import json
import math
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import paired_metric_series as p
from tools.experiment.digest import wrap


def sample():
    def replica(seed, values):
        return {
            "seed": seed,
            "samples": [
                {"tick": "0", "metrics": {"gini": values[0], "wealth": 10}},
                {"tick": str(2**53 + 1), "metrics": {"gini": values[1], "wealth": 20}},
            ],
        }

    return {
        "model": "exchange",
        "baseline_label": "base",
        "treatment_label": "test",
        "baseline": [
            replica(str(2**64 - 1), [0.1, 0.2]),
            replica("2", [0.2, None]),
            replica("3", [0.3, 0.4]),
        ],
        "treatment": [
            replica("3", [0.6, 0.5]),
            replica(str(2**64 - 1), [0.2, 0.3]),
            replica("2", [0.4, 0.4]),
        ],
    }


class PairedMetricSeriesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = p.create(sample())

    def test_seed_alignment_and_preserved_ids(self):
        value = p.inspect(self.record)
        self.assertEqual(
            [r["seed"] for r in value["records"]], [str(2**64 - 1), "2", "3"]
        )
        self.assertEqual(value["ticks"], ["0", str(2**53 + 1)])
        self.assertEqual(value["metrics"], ["gini", "wealth"])
        pairs = p.pairs(self.record, "0", "gini")
        self.assertEqual([r["seed"] for r in pairs], [str(2**64 - 1), "2", "3"])
        for row, expected in zip(pairs, [0.1, 0.2, 0.3]):
            self.assertAlmostEqual(row["difference"], expected)
        self.assertEqual(len(p.seed_series(self.record, "2", "gini")), 2)
        self.assertIsNone(p.seed_series(self.record, "2", "gini")[1]["difference"])

    def test_summary_and_missing(self):
        result = p.summarize(self.record, "0", "gini")
        self.assertEqual(
            (result["total"], result["complete"], result["excluded"]), (3, 3, 0)
        )
        self.assertAlmostEqual(result["mean_difference"], 0.2)
        self.assertAlmostEqual(result["median_difference"], 0.2)
        self.assertAlmostEqual(result["sample_stddev"], 0.1)
        self.assertAlmostEqual(result["standard_error"], 0.1 / math.sqrt(3))
        self.assertAlmostEqual(result["paired_effect_size"], 2)
        self.assertAlmostEqual(result["paired_correlation"], 1)
        self.assertEqual(
            (result["higher"], result["lower"], result["equal"]), (3, 0, 0)
        )
        later = p.summarize(self.record, str(2**53 + 1), "gini")
        self.assertEqual(
            (
                later["complete"],
                later["excluded"],
                later["baseline_missing"],
                later["treatment_missing"],
            ),
            (2, 1, 1, 0),
        )
        self.assertEqual(len(p.summary_series(self.record, "gini")), 2)
        constant = p.summarize(self.record, "0", "wealth")
        self.assertIsNone(constant["paired_effect_size"])
        self.assertIsNone(constant["paired_correlation"])
        self.assertEqual(constant["equal"], 3)

    def test_bootstrap_reproducibility_and_missing(self):
        result = p.bootstrap(self.record, "0", "gini", 17, 100, 0.9)
        self.assertEqual(result, p.bootstrap(self.record, "0", "gini", 17, 100, 0.9))
        self.assertEqual((result["complete"], result["excluded"]), (3, 0))
        self.assertLessEqual(result["lower"], result["upper"])
        for args in (
            (True, 10, 0.9),
            (1, True, 0.9),
            (1, 0, 0.9),
            (1, 10, 1),
            (1, 10, float("nan")),
        ):
            with self.assertRaises(ValueError):
                p.bootstrap(self.record, "0", "gini", *args)
        data = sample()
        for row in data["baseline"][1:]:
            row["samples"][0]["metrics"]["gini"] = None
        with self.assertRaisesRegex(ValueError, "two complete"):
            p.bootstrap(p.create(data), "0", "gini", 1, 5, 0.9)

    def test_numerical_stability(self):
        self.assertAlmostEqual(p._stddev([1e16, 1e16 + 2]), math.sqrt(2))
        self.assertEqual(p._mean([1e308, 1e308]), 1e308)
        self.assertEqual(p._mean([5e-324, 1e-323]), 1e-323)
        self.assertAlmostEqual(p._correlation([1e16, 1e16 + 2, 1e16 + 4], [0, 2, 4]), 1)
        self.assertEqual(p._midpoint(1e308, 1e308), 1e308)
        self.assertEqual(p._midpoint(-1e308, 1e308), 0)
        with self.assertRaises(ValueError):
            p._stddev([-1.7e308, 1.7e308])

    def test_native_exchange_integration(self):
        def outcome(seed, minimum):
            model = abmseed.Exchange(10, minimum, seed)
            rows = []
            for tick in (0, 2, 4):
                result = model.step(0 if tick == 0 else 2)
                rows.append(
                    {
                        "tick": tick,
                        "metrics": {"gini": result["gini"], "total": result["total"]},
                    }
                )
            return {"seed": seed, "samples": rows}

        data = {
            "model": "exchange",
            "baseline_label": "one",
            "treatment_label": "two",
            "baseline": [outcome(seed, 1) for seed in (1, 2)],
            "treatment": [outcome(seed, 2) for seed in (2, 1)],
        }
        record = p.create(data)
        self.assertEqual(p.summarize(record, 4, "total")["mean_difference"], 0)
        expected = (
            outcome(1, 2)["samples"][-1]["metrics"]["gini"]
            - outcome(1, 1)["samples"][-1]["metrics"]["gini"]
        )
        self.assertEqual(p.pairs(record, 4, "gini")[0]["difference"], expected)

    def test_invalid_inputs_and_tampering(self):
        for mutation in (
            "duplicate",
            "missing-seed",
            "repeated-tick",
            "mismatched-tick",
            "missing-metric",
            "bad-name",
            "bool",
            "huge-int",
            "overflow",
        ):
            data = copy.deepcopy(sample())
            if mutation == "duplicate":
                data["baseline"][1]["seed"] = data["baseline"][0]["seed"]
            elif mutation == "missing-seed":
                data["treatment"][0]["seed"] = "99"
            elif mutation == "repeated-tick":
                data["baseline"][0]["samples"][1]["tick"] = "0"
            elif mutation == "mismatched-tick":
                data["treatment"][0]["samples"][1]["tick"] = "8"
            elif mutation == "missing-metric":
                del data["baseline"][0]["samples"][0]["metrics"]["gini"]
            elif mutation == "bad-name":
                data["model"] = "=bad"
            elif mutation == "bool":
                data["baseline"][0]["samples"][0]["metrics"]["gini"] = True
            elif mutation == "huge-int":
                data["baseline"][0]["samples"][0]["metrics"]["gini"] = 2**53 + 1
            else:
                data["baseline"][0]["samples"][0]["metrics"]["gini"] = -1e308
                data["treatment"][1]["samples"][0]["metrics"]["gini"] = 1e308
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                p.create(data)
        for tick, metric in [(True, "gini"), ("00", "gini"), ("0", "bad")]:
            with self.assertRaises(ValueError):
                p.pairs(self.record, tick, metric)
        bad = copy.deepcopy(self.record)
        bad["payload"]["records"][0]["samples"][0]["baseline"]["gini"] = 9
        with self.assertRaises(ValueError):
            p.inspect(bad)
        bad = wrap(bad["payload"])
        bad["payload"]["ticks"] = ["00", str(2**53 + 1)]
        bad = wrap(bad["payload"])
        with self.assertRaises(ValueError):
            p.inspect(bad)

    def test_csv_and_all_cli(self):
        out = io.StringIO()
        p.write_pairs(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 12)
        out = io.StringIO()
        p.write_summaries(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 4)
        calls = {
            "create": sample(),
            "inspect": self.record,
            "pairs": {"record": self.record, "tick": "0", "metric": "gini"},
            "summary": {"record": self.record, "tick": "0", "metric": "gini"},
            "summary-series": {"record": self.record, "metric": "gini"},
            "seed-series": {"record": self.record, "seed": "2", "metric": "gini"},
            "bootstrap": {
                "record": self.record,
                "tick": "0",
                "metric": "gini",
                "seed": 7,
                "resamples": 10,
                "confidence": 0.9,
            },
            "pairs-csv": self.record,
            "summaries-csv": self.record,
        }
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.paired_metric_series",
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
