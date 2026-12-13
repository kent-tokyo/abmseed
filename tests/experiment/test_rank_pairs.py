import unittest
import abmseed
from tools.experiment.rank_pairs import select


class RankPairs(unittest.TestCase):
    def test_stable_order_and_nulls(self):
        c = abmseed.compare(8, 8, 80, [30, 40], [3, 2, 1, 0], 2)
        for pair, value in zip(c["pairs"], [0.6, 0.1, 0.9, None]):
            pair["baseline"]["same_neighbor_share"] = 0.5
            pair["treatment"]["same_neighbor_share"] = value
            pair["delta"] = value - 0.5 if value is not None else None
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
