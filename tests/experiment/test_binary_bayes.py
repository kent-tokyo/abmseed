import math
import random
import unittest

from abmseed.binary_bayes import BinaryPosterior


class BinaryBayesTest(unittest.TestCase):
    def test_updates_and_state(self):
        prior = BinaryPosterior()
        post = prior.update(8, 2)
        self.assertEqual((prior.alpha, prior.beta, prior.observations), (1, 1, 0))
        self.assertEqual((post.alpha, post.beta, post.observations), (9, 3, 10))
        self.assertEqual(prior.update_outcomes([True, False, True]), prior.update(2, 1))
        self.assertEqual(prior.update(3, 1).combine(prior.update(5, 1)), post)
        with self.assertRaises(ValueError):
            post.combine(BinaryPosterior(2, 1))

    def test_posterior_summary(self):
        post = BinaryPosterior(2, 3)
        self.assertEqual(post.mean(), .4)
        self.assertAlmostEqual(post.variance(), .04)
        self.assertAlmostEqual(post.standard_deviation(), .2)
        self.assertAlmostEqual(post.mode(), 1 / 3)
        self.assertIsNone(BinaryPosterior().mode())
        self.assertEqual(BinaryPosterior(.5, 2).mode(), 0)
        self.assertEqual(BinaryPosterior(2, .5).mode(), 1)
        self.assertIsNone(BinaryPosterior(.5, .5).mode())

    def test_posterior_distribution(self):
        uniform = BinaryPosterior()
        self.assertAlmostEqual(uniform.density(.4), 1)
        self.assertAlmostEqual(uniform.log_density(.4), 0)
        self.assertAlmostEqual(uniform.cdf(.4), .4)
        self.assertAlmostEqual(uniform.survival(.4), .6)
        self.assertAlmostEqual(uniform.quantile(.4), .4)
        self.assertAlmostEqual(uniform.probability_above(.4), .6)
        self.assertAlmostEqual(uniform.probability_between(.2, .8), .6)
        lo, hi = uniform.credible_interval(.9)
        self.assertAlmostEqual(lo, .05)
        self.assertAlmostEqual(hi, .95)
        self.assertEqual((uniform.quantile(0), uniform.quantile(1)), (0, 1))
        self.assertEqual(BinaryPosterior(2, 2).density(0), 0)
        self.assertEqual(BinaryPosterior(.5, 2).density(0), math.inf)
        self.assertEqual(BinaryPosterior(2, .5).log_density(1), math.inf)

    def test_evidence(self):
        post = BinaryPosterior().update(2, 1)
        self.assertAlmostEqual(math.exp(post.log_sequence_evidence()), 1 / 12)
        self.assertAlmostEqual(math.exp(post.log_count_evidence()), 1 / 4)

    def test_predictive(self):
        uniform = BinaryPosterior()
        self.assertAlmostEqual(uniform.predictive_mean(4), 2)
        self.assertAlmostEqual(uniform.predictive_variance(4), 2)
        self.assertAlmostEqual(uniform.predictive_standard_deviation(4), math.sqrt(2))
        for k in range(5):
            self.assertAlmostEqual(uniform.predictive_pmf(k, 4), .2)
            self.assertAlmostEqual(math.exp(uniform.predictive_log_pmf(k, 4)), .2)
        self.assertAlmostEqual(uniform.predictive_cdf(1, 4), .4)
        self.assertAlmostEqual(uniform.predictive_survival(1, 4), .6)
        self.assertEqual(uniform.predictive_quantile(.35, 4), 1)
        self.assertEqual(uniform.predictive_interval(4, .9), (0, 4))
        self.assertEqual(uniform.predictive_quantile(0, 4), 0)
        self.assertEqual(uniform.predictive_quantile(1, 4), 4)
        self.assertEqual(uniform.predictive_pmf(5, 4), 0)
        self.assertEqual(uniform.predictive_cdf(5, 4), 1)
        self.assertEqual(uniform.predictive_survival(5, 4), 0)
        self.assertEqual(uniform.predictive_pmf(0, 0), 1)

    def test_invalid(self):
        for values in [(0, 1), (-1, 1), (float('nan'), 1), (True, 1), (100000, 1)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                BinaryPosterior(*values)
        p = BinaryPosterior()
        for outcomes in ([1, 0], [True, None]):
            with self.assertRaises(ValueError):
                p.update_outcomes(outcomes)
        for fn, arg in [(p.cdf, -.1), (p.quantile, float('nan')), (p.update, -1), (p.predictive_mean, 1001), (p.predictive_mean, True), (p.credible_interval, 1)]:
            with self.subTest(fn=fn), self.assertRaises((ValueError, TypeError)):
                fn(arg)
        with self.assertRaises(ValueError):
            p.probability_between(.8, .2)
        with self.assertRaises(ValueError):
            BinaryPosterior(10**1000, 1)
        with self.assertRaises(ValueError):
            p.update(10**1000, 0)

    def test_scipy_reference(self):
        try:
            from scipy.stats import beta, betabinom
        except ImportError:
            self.skipTest('optional SciPy reference')
        for a, b in [(1, 1), (.01, 2), (.1, .2), (.5, 2), (2, 3), (10, 20), (100, 100), (1, 500), (500, 1), (10000, 5000)]:
            post = BinaryPosterior(a, b)
            for x in [.0001, .01, .1, .3, .5, .9, .99, .9999]:
                self.assertAlmostEqual(post.cdf(x), beta.cdf(x, a, b), delta=2e-10)
                self.assertAlmostEqual(post.survival(x), beta.sf(x, a, b), delta=2e-10)
            for q in [.01, .1, .5, .9, .99]:
                actual, expected = post.quantile(q), beta.ppf(q, a, b)
                self.assertAlmostEqual(actual, expected, delta=max(1e-300, abs(expected) * 1e-7))
            for n in [0, 1, 10, 100]:
                for k in sorted({0, n // 2, n}):
                    self.assertAlmostEqual(post.predictive_pmf(k, n), betabinom.pmf(k, n, a, b), delta=2e-10)
                    self.assertAlmostEqual(post.predictive_cdf(k, n), betabinom.cdf(k, n, a, b), delta=2e-10)
                    self.assertAlmostEqual(post.predictive_survival(k, n), betabinom.sf(k, n, a, b), delta=2e-10)


    def test_scipy_seeded_reference(self):
        try:
            from scipy.stats import beta, betabinom
        except ImportError:
            self.skipTest('optional SciPy reference')
        rng = random.Random(112)
        for _ in range(40):
            a, b = 10 ** rng.uniform(-2, 4), 10 ** rng.uniform(-2, 4)
            post = BinaryPosterior(a, b)
            x, q = rng.random(), rng.uniform(.01, .99)
            self.assertAlmostEqual(post.cdf(x), beta.cdf(x, a, b), delta=2e-9)
            self.assertAlmostEqual(post.quantile(q), beta.ppf(q, a, b), delta=2e-9)
            n = rng.randrange(1, 1001)
            k = rng.randrange(n + 1)
            self.assertAlmostEqual(post.predictive_pmf(k, n), betabinom.pmf(k, n, a, b), delta=2e-9)


if __name__ == '__main__':
    unittest.main()
