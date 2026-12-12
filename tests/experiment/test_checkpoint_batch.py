"""Coverage for multi-seed checkpoint operations and input integrity."""

import copy
import csv
import io
import json
import subprocess
import sys
import unittest
import abmseed
from tools.experiment import checkpoint_batch as cb
from tools.experiment.digest import wrap
from tools.experiment.schelling_checkpoint import create, advance


def batch(seeds=None):
    return cb.create(16, 16, 80, 30, [17, 18] if seeds is None else seeds)


class CheckpointBatch(unittest.TestCase):
    def test_01_seed_order_and_duplicates(self):
        b = batch([9, 1, 9])
        self.assertEqual([r["seed"] for r in cb.inspect(b)["entries"]], ["9", "1", "9"])

    def test_02_u64_maximum(self):
        self.assertEqual(
            cb.inspect(batch([2**64 - 1]))["entries"][0]["seed"], str(2**64 - 1)
        )

    def test_03_empty_seeds(self):
        with self.assertRaises(ValueError):
            batch([])

    def test_04_boolean_seed(self):
        with self.assertRaises(ValueError):
            batch([True])

    def test_05_invalid_seed_text(self):
        with self.assertRaises(ValueError):
            batch(["+1"])

    def test_06_seed_overflow(self):
        with self.assertRaises(ValueError):
            batch([2**64])

    def test_model_parameters_reject_boolean_values(self):
        for args in [
            (True, 8, 80, 30, [1]),
            (8, 8, True, 30, [1]),
            (8, 8, 80, True, [1]),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                cb.create(*args)

    def test_07_invalid_outer_digest(self):
        b = batch()
        b["digest"] = "0" * 64
        with self.assertRaises(ValueError):
            cb.inspect(b)

    def test_08_bad_entry_index(self):
        b = batch()
        b["payload"]["entries"][0]["index"] = 1
        with self.assertRaises(ValueError):
            cb.inspect(wrap(b["payload"]))

    def test_09_bad_seed_metadata(self):
        b = batch()
        b["payload"]["entries"][0]["seed"] = "7"
        with self.assertRaises(ValueError):
            cb.inspect(wrap(b["payload"]))

    def test_10_bad_tick_metadata(self):
        b = batch()
        b["payload"]["tick"] = "1"
        with self.assertRaises(ValueError):
            cb.inspect(wrap(b["payload"]))

    def test_11_inspection_is_detached(self):
        b = batch()
        original = copy.deepcopy(b)
        info = cb.inspect(b)
        info["entries"][0]["seed"] = "changed"
        self.assertEqual(b, original)

    def test_12_advance_matches_individual_runs(self):
        b = batch()
        result = cb.inspect(cb.advance(b, 5))
        for row in result["entries"]:
            self.assertEqual(
                row["checkpoint"],
                advance(create(16, 16, 80, 30, int(row["seed"])), 5)["checkpoint"],
            )
        self.assertEqual(cb.inspect(b)["tick"], "0")

    def test_13_zero_advance(self):
        b = batch()
        self.assertEqual(cb.advance(b, 0), b)

    def test_14_invalid_steps(self):
        for steps in (-1, True, 2**32):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                cb.advance(batch(), steps)

    def test_15_fork_preserves_states(self):
        b = cb.advance(batch(), 3)
        f = cb.fork(b, 70)
        result = cb.compare(b, f)
        self.assertEqual(
            [p["comparison"]["agents_moved"] for p in result["pairs"]], [0, 0]
        )
        self.assertEqual(cb.inspect(f)["threshold"], 70)

    def test_16_invalid_threshold(self):
        for value in (-1, True, 101):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cb.fork(batch(), value)

    def test_17_comparison_checks_seed_order(self):
        with self.assertRaisesRegex(ValueError, "seeds"):
            cb.compare(batch([1, 2]), batch([2, 1]))

    def test_18_first_divergence_matches_engine(self):
        b = batch([75])
        f = cb.fork(b, 40)
        actual = cb.divergence(b, f, 4)["pairs"][0]
        expected = abmseed.replay_record(
            abmseed.create_record(16, 16, 80, [30, 40], 75, 4)
        )
        self.assertEqual(actual["first_decision"], expected["first_decision"])
        self.assertEqual(actual["first_movement"], expected["first_movement"])

    def test_19_summary_missing_share(self):
        b = cb.create(8, 8, 0, 40, [1, 2])
        s = cb.summarize(b)
        self.assertEqual(
            (s["replicas"], s["valid_shares"], s["mean_share"]), (2, 0, None)
        )

    def test_20_csv_preserves_seed_and_tick(self):
        b = cb.advance(batch([2**64 - 1, 1]), 2)
        out = io.StringIO(newline="")
        cb.write_csv(b, out)
        rows = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual([r["seed"] for r in rows], [str(2**64 - 1), "1"])
        self.assertEqual([r["tick"] for r in rows], ["2", "2"])

    def test_large_tick_remains_decimal_text(self):
        data = batch([1])["payload"]
        data["tick"] = str(2**53 + 1)
        cp = data["entries"][0]["checkpoint"]["payload"]
        cp["checkpoint"]["tick"] = data["tick"]
        data["entries"][0]["checkpoint"] = wrap(cp)
        state = wrap(data)
        self.assertEqual(cb.summarize(state)["tick"], str(2**53 + 1))
        self.assertEqual(cb.inspect(cb.advance(state, 1))["tick"], str(2**53 + 2))

    def test_cli_roundtrip(self):
        cmd = [sys.executable, "-m", "tools.experiment.checkpoint_batch"]
        spec = {
            "width": 8,
            "height": 8,
            "density": 80,
            "threshold": 30,
            "seeds": [1, 2],
        }
        out = subprocess.check_output(
            cmd + ["create"], input=json.dumps(spec), text=True
        )
        summary = subprocess.check_output(cmd + ["summary"], input=out, text=True)
        self.assertEqual(json.loads(summary)["replicas"], 2)


if __name__ == "__main__":
    unittest.main()
