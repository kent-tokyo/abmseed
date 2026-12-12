import unittest
import abmseed
from tools.experiment.rank_pairs import select


class RankPairs(unittest.TestCase):
    def test_stable_order_and_nulls(self):
        c = abmseed.compare(8, 8, 80, [30, 40], [3, 2, 1, 0], 2)
        for pair, value in zip(c["pairs"], [0.1, -0.4, 0.4, None]):
            pair["delta"] = value
        self.assertEqual([r["seed"] for r in select(c, 2)], ["2", "1"])
        self.assertEqual(len(select(c, 10)), 3)
        with self.assertRaises(ValueError):
            select(c, 0)
        c["version"] = "wrong"
        with self.assertRaisesRegex(ValueError, "version"):
            select(c, 1)
        c["version"] = abmseed.__version__
        c["pairs"][0]["delta"] = float("nan")
        with self.assertRaises(ValueError):
            select(c, 1)


if __name__ == "__main__":
    unittest.main()
