import math
import random
import unittest

from abmseed import inequality as q

VALUES = [0, 1, 2, 3]


class PythonInequalityTests(unittest.TestCase):
    def test_01_total(self): self.assertEqual(q.total(VALUES), 6)
    def test_02_mean(self): self.assertEqual(q.mean(VALUES), 1.5)
    def test_03_median(self): self.assertEqual(q.median(VALUES), 1.5)
    def test_04_quantile(self): self.assertEqual(q.quantile(VALUES, .25), .75)
    def test_05_variance(self):
        self.assertEqual(q.variance(VALUES), 1.25)
        self.assertAlmostEqual(q.variance(VALUES, ddof=1), 5 / 3)
        self.assertIsNone(q.variance([1], ddof=1))
    def test_06_standard_deviation(self): self.assertAlmostEqual(q.standard_deviation(VALUES), math.sqrt(1.25))
    def test_07_coefficient_of_variation(self): self.assertAlmostEqual(q.coefficient_of_variation(VALUES), math.sqrt(1.25) / 1.5)
    def test_08_zero_fraction(self): self.assertEqual(q.zero_fraction(VALUES), .25)
    def test_09_lorenz_curve(self):
        expected = [(0, 0), (.25, 0), (.5, 1/6), (.75, .5), (1, 1)]
        for actual, pair in zip(q.lorenz_curve(VALUES), expected):
            self.assertAlmostEqual(actual[0], pair[0]); self.assertAlmostEqual(actual[1], pair[1])
    def test_10_generalized_lorenz_curve(self):
        self.assertEqual(q.generalized_lorenz_curve(VALUES), [(0, 0), (.25, 0), (.5, .25), (.75, .75), (1, 1.5)])
    def test_11_gini(self): self.assertAlmostEqual(q.gini(VALUES), 5 / 12)
    def test_12_hoover(self): self.assertAlmostEqual(q.hoover(VALUES), 1 / 3)
    def test_13_relative_mean_deviation(self): self.assertAlmostEqual(q.relative_mean_deviation(VALUES), 2 / 3)
    def test_14_theil_t(self):
        ratios = [2/3, 4/3, 2]
        self.assertAlmostEqual(q.theil_t(VALUES), sum(x * math.log(x) for x in ratios) / 4)
    def test_15_mean_log_deviation(self):
        self.assertIsNone(q.mean_log_deviation(VALUES))
        self.assertAlmostEqual(q.mean_log_deviation([1, 2, 3]), math.log(4/3) / 3)
    def test_16_generalized_entropy(self):
        self.assertAlmostEqual(q.generalized_entropy(VALUES, 2), 5 / 18)
        self.assertAlmostEqual(q.generalized_entropy(VALUES, 1), q.theil_t(VALUES))
        self.assertAlmostEqual(q.generalized_entropy([1, 2, 3], 0), q.mean_log_deviation([1, 2, 3]))
        self.assertIsNone(q.generalized_entropy(VALUES, -1))
    def test_17_atkinson(self):
        self.assertEqual(q.atkinson(VALUES, 1), 1)
        self.assertAlmostEqual(q.atkinson([1, 4], 1), .2)
        self.assertAlmostEqual(q.atkinson([1, 4], .5), .1)
        self.assertEqual(q.atkinson([1, 4], 0), 0)
    def test_18_bottom_share(self): self.assertEqual(q.bottom_share(VALUES, .4), .1)
    def test_19_top_share(self): self.assertEqual(q.top_share(VALUES, .1), .2)
    def test_20_palma_ratio(self): self.assertEqual(q.palma_ratio(VALUES), 2)
    def test_21_percentile_ratio(self): self.assertEqual(q.percentile_ratio(VALUES), 9)
    def test_22_income_range(self): self.assertEqual(q.income_range(VALUES), 3)
    def test_23_interquantile_range(self): self.assertEqual(q.interquantile_range(VALUES), 1.5)
    def test_24_poverty_count(self): self.assertEqual(q.poverty_count(VALUES, 2), 2)
    def test_25_poverty_headcount(self): self.assertEqual(q.poverty_headcount(VALUES, 2), .5)
    def test_26_poverty_gap(self): self.assertEqual(q.poverty_gap(VALUES, 2), .375)
    def test_27_poverty_gap_squared(self): self.assertEqual(q.poverty_gap_squared(VALUES, 2), .3125)
    def test_28_fgt_index(self):
        self.assertEqual(q.fgt_index(VALUES, 2, 0), q.poverty_headcount(VALUES, 2))
        self.assertEqual(q.fgt_index(VALUES, 2, 1), q.poverty_gap(VALUES, 2))
        self.assertEqual(q.fgt_index(VALUES, 2, 2), q.poverty_gap_squared(VALUES, 2))
    def test_29_watts_poverty(self):
        self.assertIsNone(q.watts_poverty(VALUES, 2))
        self.assertAlmostEqual(q.watts_poverty([1, 2, 3], 2), math.log(2) / 3)
        self.assertEqual(q.watts_poverty([3, 4], 2), 0)
    def test_30_theil_decomposition(self):
        result = q.theil_decomposition([1, 2, 3, 4], ['a', 'a', 'b', 'b'])
        self.assertAlmostEqual(result['total'], result['within'] + result['between'])
        self.assertAlmostEqual(result['total'], q.theil_t([1, 2, 3, 4]))
        self.assertEqual([r['group'] for r in result['groups']], ['a', 'b'])
        result = q.theil_decomposition([0, 0, 1, 2], ['a', 'a', 'b', 'b'])
        self.assertIsNone(result['groups'][0]['theil'])
        self.assertEqual(result['groups'][0]['within'], 0)
        self.assertAlmostEqual(result['total'], result['within'] + result['between'])

    def test_zero_and_constant_distributions(self):
        self.assertEqual(q.gini([4, 4, 4]), 0)
        self.assertEqual(q.theil_t([4, 4, 4]), 0)
        self.assertEqual(q.atkinson([4, 4, 4], 2), 0)
        self.assertIsNone(q.gini([0, 0]))
        self.assertIsNone(q.hoover([0, 0]))
        self.assertIsNone(q.lorenz_curve([0, 0]))
        self.assertEqual(q.generalized_lorenz_curve([0, 0]), [(0, 0), (.5, 0), (1, 0)])
        self.assertIsNone(q.palma_ratio([0, 0]))
        self.assertIsNone(q.theil_decomposition([0, 0], ['a', 'b']))

    def test_permutation_and_scale_invariance(self):
        values = [0, 2, 4, 7]
        for fn in [q.gini, q.hoover, q.theil_t, q.coefficient_of_variation]:
            with self.subTest(fn=fn.__name__):
                self.assertEqual(fn(values), fn(list(reversed(values))))
                self.assertAlmostEqual(fn(values), fn([x * 10 for x in values]))
        self.assertAlmostEqual(q.atkinson(values, .5), q.atkinson([x * 10 for x in values], .5))

    def test_precision_large_offset_and_tiny_shares(self):
        values = [10**16, 10**16 + 2]
        self.assertAlmostEqual(q.gini(values), 2 / (2 * (2 * 10**16 + 2)))
        self.assertEqual(q.bottom_share([1e100, 5e-324], .5), None)
        self.assertGreater(q.theil_t([1e100, 5e-324]), 0)
        self.assertEqual(q.generalized_entropy([1, 2, 3], 1 + 2e-16), q.theil_t([1, 2, 3]))

    def test_invalid_inputs_and_limits(self):
        calls = [lambda: q.mean([]), lambda: q.mean([True]), lambda: q.mean([-1]),
                 lambda: q.mean([float('nan')]), lambda: q.mean([float('inf')]), lambda: q.mean([1e101]),
                 lambda: q.mean([1] * 10001), lambda: q.quantile([1], 1.1), lambda: q.variance([1], ddof=2),
                 lambda: q.generalized_entropy([1], -6), lambda: q.atkinson([1], -1),
                 lambda: q.bottom_share([1], 1.1), lambda: q.percentile_ratio([1], .9, .1),
                 lambda: q.interquantile_range([1], .5, .5), lambda: q.poverty_count([1], 0),
                 lambda: q.fgt_index([1], 2, 11), lambda: q.theil_decomposition([1, 2], ['a']),
                 lambda: q.theil_decomposition([1], [''])]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_native_exchange_gini_reference(self):
        import abmseed
        for seed in range(10):
            model = abmseed.Exchange(64, 10, seed)
            result = model.step(50)
            self.assertAlmostEqual(q.gini(model.balances()), result['gini'], places=14)

    def test_optional_scipy_and_bruteforce_reference(self):
        try:
            from scipy import stats
        except ImportError:
            self.skipTest('scipy is not installed')
        rng = random.Random(671)
        for _ in range(50):
            values = [rng.randint(1, 100) for _ in range(20)]
            brute = sum(abs(a - b) for a in values for b in values) / (2 * len(values) * sum(values))
            self.assertAlmostEqual(q.gini(values), brute, places=14)
            self.assertAlmostEqual(q.theil_t(values), float(stats.entropy(values, [1] * len(values))), places=13)


if __name__ == '__main__': unittest.main()
