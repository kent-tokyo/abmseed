import math
import unittest

from abmseed.weighted_sample import WeightedSample


class WeightedSampleTests(unittest.TestCase):
    def setUp(self):
        self.sample = WeightedSample([1, 2, 3, 99], [1, 2, 1, 0])

    def test_diagnostics(self):
        s = self.sample
        self.assertEqual(s.count(), 4)
        self.assertEqual(s.support_size(), 3)
        self.assertEqual(s.values(), [1, 2, 3, 99])
        self.assertEqual(s.normalized_weights(), [.25, .5, .25, 0])
        self.assertAlmostEqual(s.effective_sample_size(), 8 / 3)
        self.assertAlmostEqual(s.relative_effective_sample_size(), 2 / 3)
        self.assertAlmostEqual(s.weight_entropy(), -(.5 * math.log(.5) + .5 * math.log(.25)))
        self.assertAlmostEqual(s.weight_perplexity(), math.exp(s.weight_entropy()))
        self.assertEqual(s.maximum_weight(), .5)
        self.assertEqual(s.mean(), 2)
        self.assertAlmostEqual(s.variance(), .5)
        self.assertAlmostEqual(s.standard_deviation(), math.sqrt(.5))
        self.assertAlmostEqual(s.corrected_variance(), .8)
        self.assertAlmostEqual(s.monte_carlo_standard_error(), math.sqrt(.5 / (8 / 3)))

    def test_distribution(self):
        s = self.sample
        self.assertEqual([s.cdf(x) for x in (0, 1, 2, 3, 99)], [0, .25, .75, 1, 1])
        self.assertEqual([s.survival(x) for x in (0, 1, 2, 3)], [1, .75, .25, 0])
        self.assertEqual(s.probability_between(1, 2), .75)
        self.assertEqual(s.probability_between(2, 2), .5)
        self.assertEqual([s.quantile(p) for p in (0, .25, .5, .75, 1)], [1, 1, 2, 2, 3])
        self.assertEqual(s.median(), 2)
        self.assertEqual(s.equal_tailed_interval(.9), (1, 3))
        duplicate = WeightedSample([2, 2, 3], [1, 2, 1])
        self.assertEqual(duplicate.cdf(2), .75)
        self.assertEqual(duplicate.quantile(.75), 2)

    def test_log_weights_and_scaling(self):
        a = WeightedSample.from_log_weights([1, 2, 3, 4], [-10000, -9999, -10000, -math.inf])
        b = WeightedSample([1, 2, 3, 4], [1, math.e, 1, 0])
        for x, y in zip(a.normalized_weights(), b.normalized_weights()):
            self.assertAlmostEqual(x, y)
        self.assertAlmostEqual(WeightedSample([1, 2], [1e308, 1e308]).mean(), 1.5)
        self.assertEqual(WeightedSample([1, 2], [1e-300, 1e300]).support_size(), 1)
        self.assertEqual(WeightedSample([0, 1], [1, 1e-20]).quantile(1), 1)

    def test_numerical_boundaries(self):
        self.assertAlmostEqual(WeightedSample([10**16, 10**16 + 2], [1, 1]).variance(), 1)
        self.assertAlmostEqual(WeightedSample([0, 1], [1, 1e-20]).corrected_variance(), .5)
        with self.assertRaises(OverflowError):
            WeightedSample([-1e308, 1e308], [1, 1]).variance()
        self.assertIsNone(WeightedSample([1, 2], [0, 1]).corrected_variance())
        self.assertEqual(WeightedSample([1e308, 1e308], [1, 1]).variance(), 0)

    def test_sampling_algorithms(self):
        s = self.sample
        for method in (s.multinomial_indices, s.systematic_indices, s.stratified_indices, s.residual_indices):
            self.assertEqual(method(100, 42), method(100, 42))
            self.assertEqual(len(method(100, 42)), 100)
            self.assertEqual(method(0, 42), [])
            self.assertTrue(set(method(1000, 42)) <= {0, 1, 2})
            with self.assertRaises(ValueError):
                method(-1, 0)
            with self.assertRaises(ValueError):
                method(2, True)
        self.assertEqual(s.systematic_indices(4, 42), [0, 1, 1, 2])
        self.assertEqual(s.stratified_indices(4, 42), [0, 1, 1, 2])
        self.assertEqual(s.residual_indices(4, 42), [0, 1, 1, 2])
        self.assertEqual(WeightedSample([1, 2, 3], [0, 1, 0]).multinomial_indices(100, 2), [1] * 100)

    def test_deterministic_empirical_sampling(self):
        s = self.sample
        # Fixed seeds check that each algorithm respects weights, not inference guarantees.
        for method in (s.multinomial_indices, s.systematic_indices, s.stratified_indices, s.residual_indices):
            result = method(10000, 7)
            for i, expected in enumerate((.25, .5, .25)):
                self.assertLess(abs(result.count(i) / len(result) - expected), .025)

    def test_copies(self):
        values, weights = [1, 2], [1, 1]
        s = WeightedSample(values, weights)
        values[0] = 999
        weights[0] = 0
        s.values()[0] = 999
        s.normalized_weights()[0] = 0
        self.assertEqual(s.mean(), 1.5)

    def test_invalid(self):
        for values, weights in [([], []), ([1], []), ([1], [0]), ([1], [-1]), ([float('inf')], [1]), ([True], [1]), ([1], [float('nan')]), ([10**1000], [1])]:
            with self.subTest(values=values, weights=weights), self.assertRaises(ValueError):
                WeightedSample(values, weights)
        for weights in [[-math.inf, -math.inf], [0, math.inf], [0, math.nan], [0, True]]:
            with self.assertRaises(ValueError):
                WeightedSample.from_log_weights([1, 2], weights)
        for f, arg in [(self.sample.quantile, -1), (self.sample.cdf, math.nan), (self.sample.equal_tailed_interval, 1)]:
            with self.assertRaises(ValueError):
                f(arg)
        with self.assertRaises(ValueError):
            self.sample.probability_between(2, 1)

    def test_numpy_reference(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('optional NumPy reference')
        rng = np.random.default_rng(921)
        for _ in range(100):
            values = rng.normal(size=50).tolist()
            weights = rng.random(size=50).tolist()
            sample = WeightedSample(values, weights)
            expected = np.average(values, weights=weights)
            self.assertAlmostEqual(sample.mean(), expected, places=13)
            self.assertAlmostEqual(sample.variance(), np.average((np.array(values) - expected) ** 2, weights=weights), places=13)
            self.assertAlmostEqual(sample.effective_sample_size(), sum(weights) ** 2 / sum(w*w for w in weights), places=12)


if __name__ == '__main__':
    unittest.main()
