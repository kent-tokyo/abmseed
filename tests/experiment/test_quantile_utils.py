import unittest

from tools.experiment.quantile_utils import linear_quantile, nearest_rank


class QuantileTests(unittest.TestCase):
    def test_linear_interpolation_and_endpoints(self):
        values = [1, 2, 10, 20]
        for probability, expected in [(0, 1), (.25, 1.75), (.5, 6), (.75, 12.5), (1, 20)]:
            with self.subTest(probability=probability):
                self.assertEqual(linear_quantile(values, probability), expected)
        self.assertEqual(linear_quantile([7], .35), 7)

    def test_nearest_rank_and_ties(self):
        values = [1, 2, 10, 20]
        for probability, expected in [(0, 1), (.25, 1), (.5, 2), (.75, 10), (1, 20)]:
            with self.subTest(probability=probability):
                self.assertEqual(nearest_rank(values, probability), expected)
        self.assertEqual(nearest_rank([7], 1), 7)
        self.assertEqual(nearest_rank([1, 1, 2], .5), 1)
