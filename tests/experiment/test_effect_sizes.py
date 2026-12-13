import math
import random
import unittest

from tools.experiment import effect_sizes as e

A = [1, 2, 3]
B = [2, 4, 6]


class EffectSizeTests(unittest.TestCase):
    def test_01_mean_difference(self): self.assertEqual(e.mean_difference(A, B), 2)
    def test_02_paired_mean_difference(self): self.assertEqual(e.paired_mean_difference(A, B), 2)
    def test_03_median_difference(self): self.assertEqual(e.median_difference(A, B), 2)
    def test_04_paired_median_difference(self): self.assertEqual(e.paired_median_difference(A, B), 2)

    def test_05_cohens_d(self):
        self.assertAlmostEqual(e.cohens_d(A, B), 2 / math.sqrt(2.5))
        self.assertIsNone(e.cohens_d([1, 1], [2, 2]))

    def test_06_hedges_g(self):
        correction = math.gamma(2) / (math.sqrt(2) * math.gamma(1.5))
        self.assertAlmostEqual(e.hedges_g(A, B), e.cohens_d(A, B) * correction)

    def test_07_glass_delta(self): self.assertEqual(e.glass_delta(A, B), 2)
    def test_08_unpooled_d(self): self.assertAlmostEqual(e.unpooled_d(A, B), 2 / math.sqrt(2.5))
    def test_09_paired_dz(self): self.assertEqual(e.paired_dz(A, B), 2)
    def test_10_paired_dav(self): self.assertAlmostEqual(e.paired_dav(A, B), 2 / math.sqrt(2.5))

    def test_11_paired_drm(self):
        x, y = [1, 2, 3], [2, 4, 5]
        mx, my = 2, 11 / 3
        corr = sum((u - mx) * (v - my) for u, v in zip(x, y)) / math.sqrt(sum((u - mx)**2 for u in x) * sum((v - my)**2 for v in y))
        self.assertAlmostEqual(e.paired_drm(x, y), e.paired_dz(x, y) * math.sqrt(2 * (1 - corr)))
        self.assertIsNone(e.paired_drm(A, B))

    def test_12_paired_hedges_gz(self):
        correction = math.gamma(1) / math.gamma(.5)
        self.assertAlmostEqual(e.paired_hedges_gz(A, B), 2 * correction)

    def test_13_paired_hedges_gav(self):
        correction = math.gamma(1) / math.gamma(.5)
        self.assertAlmostEqual(e.paired_hedges_gav(A, B), e.paired_dav(A, B) * correction)

    def test_14_trimmed_mean_difference(self):
        self.assertEqual(e.trimmed_mean_difference([0, 1, 2, 3, 100], [0, 2, 3, 4, 50], .2), 1)
        with self.assertRaises(ValueError): e.trimmed_mean_difference(A, B, .5)

    def test_15_robust_median_difference(self):
        self.assertAlmostEqual(e.robust_median_difference(A, B), 2 / (1.4826 * 1.5))
        self.assertIsNone(e.robust_median_difference([1, 1], [2, 2]))

    def test_16_probability_superiority(self): self.assertEqual(e.probability_superiority([1, 2], [2, 3]), .875)
    def test_17_cliffs_delta(self): self.assertEqual(e.cliffs_delta([1, 2], [2, 3]), .75)
    def test_18_paired_probability_superiority(self): self.assertEqual(e.paired_probability_superiority([1, 2, 3], [2, 2, 1]), .5)

    def test_19_signed_rank_biserial(self):
        self.assertAlmostEqual(e.signed_rank_biserial([0, 0, 0], [1, -2, 2]), 1 / 6)
        self.assertIsNone(e.signed_rank_biserial(A, A))

    def test_20_ks_distance(self):
        self.assertEqual(e.ks_distance([0, 1, 2], [1, 2, 3]), 1 / 3)
        self.assertEqual(e.ks_distance(A, A), 0)

    def test_21_eta_squared(self): self.assertEqual(e.eta_squared([[1, 2], [3, 4]]), .8)
    def test_22_omega_squared(self): self.assertAlmostEqual(e.omega_squared([[1, 2], [3, 4]]), 7 / 11)
    def test_23_cohens_f(self): self.assertEqual(e.cohens_f([[1, 2], [3, 4]]), 2)
    def test_24_hodges_lehmann_independent(self): self.assertEqual(e.hodges_lehmann_independent([1, 2], [2, 4]), 1.5)
    def test_25_hodges_lehmann_paired(self): self.assertEqual(e.hodges_lehmann_paired([0, 0, 0], [1, 2, 3]), 2)
    def test_26_median_ratio(self): self.assertEqual(e.median_ratio([1, 2, 3], [2, 4, 6]), 2)
    def test_27_geometric_mean_ratio(self): self.assertAlmostEqual(e.geometric_mean_ratio([1, 4], [4, 16]), 4)
    def test_28_quantile_difference(self): self.assertEqual(e.quantile_difference(A, B, .25), 1.5)

    def test_direction_and_permutation(self):
        for func in [e.mean_difference, e.median_difference, e.cohens_d, e.hedges_g, e.unpooled_d, e.cliffs_delta]:
            with self.subTest(func=func.__name__):
                self.assertAlmostEqual(func(A, B), -func(B, A))
                self.assertEqual(func(A, B), func(list(reversed(A)), list(reversed(B))))
        self.assertEqual(e.probability_superiority(A, A), .5)

    def test_paired_order_matters(self):
        self.assertNotEqual(e.paired_probability_superiority([0, 1, 2], [1, 2, 3]), e.paired_probability_superiority([0, 1, 2], [3, 2, 1]))

    def test_large_offset_precision(self):
        a = [10**16, 10**16 + 2, 10**16 + 4]
        b = [10**16 + 2, 10**16 + 4, 10**16 + 6]
        self.assertEqual(e.mean_difference(a, b), 2)
        self.assertEqual(e.cohens_d(a, b), 1)
        self.assertEqual(e.paired_mean_difference(a, b), 2)

    def test_anova_edge_cases(self):
        self.assertIsNone(e.eta_squared([[1, 1], [1, 1]]))
        self.assertIsNone(e.omega_squared([[1], [2]]))
        self.assertIsNone(e.cohens_f([[1, 1], [2, 2]]))
        self.assertEqual(e.omega_squared([[0, 10], [4, 6]]), 0)

    def test_undefined_variance_and_ratios(self):
        self.assertIsNone(e.glass_delta([1, 1], [2, 3]))
        self.assertIsNone(e.paired_dz([1, 2, 3], [2, 3, 4]))
        self.assertIsNone(e.median_ratio([-1, 1], [2, 3]))
        self.assertIsNone(e.paired_drm([1, 1, 1], [1, 2, 3]))

    def test_invalid_inputs_and_limits(self):
        calls = [lambda: e.cohens_d([1], [2]), lambda: e.paired_dz([1, 2], [1]),
                 lambda: e.mean_difference([True], [1]), lambda: e.mean_difference([float('nan')], [1]),
                 lambda: e.mean_difference([float('inf')], [1]), lambda: e.mean_difference([], [1]),
                 lambda: e.mean_difference([10**101], [1]), lambda: e.mean_difference([1]*5001, [1]),
                 lambda: e.quantile_difference(A, B, 1.1), lambda: e.geometric_mean_ratio([0], [1]),
                 lambda: e.eta_squared([[1]]), lambda: e.hodges_lehmann_independent([0]*317, [0]*317),
                 lambda: e.hodges_lehmann_paired([0]*447, [1]*447)]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_optional_scipy_cross_checks(self):
        try:
            from scipy import stats
        except ImportError:
            self.skipTest('scipy is not installed')
        rng = random.Random(64)
        for _ in range(100):
            a = [rng.randrange(-5, 6) for _ in range(10)]
            b = [rng.randrange(-5, 6) for _ in range(12)]
            probability = stats.mannwhitneyu(b, a, method='asymptotic').statistic / (len(a) * len(b))
            self.assertAlmostEqual(e.probability_superiority(a, b), probability)
            self.assertAlmostEqual(e.ks_distance(a, b), stats.ks_2samp(a, b).statistic)
            d = (sum(b) / len(b) - sum(a) / len(a)) / math.sqrt(((len(a)-1)*stats.tvar(a) + (len(b)-1)*stats.tvar(b)) / (len(a)+len(b)-2))
            self.assertAlmostEqual(e.cohens_d(a, b), d)


if __name__ == '__main__': unittest.main()
