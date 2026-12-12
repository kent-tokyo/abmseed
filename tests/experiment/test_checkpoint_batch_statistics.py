import unittest
from tools.experiment import checkpoint_batch as cb


class BatchStatistics(unittest.TestCase):
    def test_interval_and_duplicate_seeds(self):
        b = cb.advance(cb.create(8, 8, 80, 30, [1, 2, 3]), 3)
        same = cb.paired_interval(b, b, 17, 0.95, 50)["interval"]
        self.assertEqual(
            (same["mean_difference"], same["lower"], same["upper"]), (0, 0, 0)
        )
        self.assertEqual(same["valid"], 3)
        repeated = cb.create(8, 8, 80, 30, [1, 1])
        with self.assertRaisesRegex(ValueError, "distinct"):
            cb.paired_interval(repeated, repeated, 17, 0.95, 50)
        empty = cb.create(8, 8, 0, 30, [1, 2])
        with self.assertRaisesRegex(ValueError, "no defined"):
            cb.paired_interval(empty, empty, 17, 0.95, 50)

    def test_trajectory_verification(self):
        initial = cb.create(8, 8, 80, 30, [1, 2])
        final = cb.advance(initial, 4)
        self.assertEqual(cb.verify_trajectory(initial, final, 4)["replicas"], 2)
        with self.assertRaisesRegex(ValueError, "differs"):
            cb.verify_trajectory(initial, final, 3)
        with self.assertRaises(ValueError):
            cb.verify_trajectory(initial, dict(final, digest="0" * 64), 4)


if __name__ == "__main__":
    unittest.main()
