import importlib.util
import math
import unittest
from tools.experiment import scipy_hypothesis as h


@unittest.skipUnless(importlib.util.find_spec('scipy'), 'optional scipy is not installed')
class HypothesisTest(unittest.TestCase):
    def test_twenty_tests_on_fixed_examples(self):
        x = [1, 2, 4, 5, 7, 9, 11, 12, 15, 18, 22, 26]
        y = [2, 4, 5, 7, 6, 10, 10, 13, 14, 20, 20, 25]
        z = [4, 5, 8, 9, 11, 14, 18, 17, 19, 23, 24, 30]
        tests = {
            'one_sample_t': lambda: h.one_sample_t(x, 3),
            'welch_t': lambda: h.welch_t(x, z),
            'paired_t': lambda: h.paired_t(x, z),
            'one_way_anova': lambda: h.one_way_anova([x, y, z]),
            'kruskal_wallis': lambda: h.kruskal_wallis([x, y, z]),
            'mann_whitney': lambda: h.mann_whitney(x, z),
            'wilcoxon_signed_rank': lambda: h.wilcoxon_signed_rank(x, z),
            'kolmogorov_smirnov_two_sample': lambda: h.kolmogorov_smirnov_two_sample(x, z),
            'shapiro_wilk': lambda: h.shapiro_wilk(x),
            'dagostino_pearson': lambda: h.dagostino_pearson(x),
            'pearson_test': lambda: h.pearson_test(x, y),
            'spearman_test': lambda: h.spearman_test(x, y),
            'kendall_test': lambda: h.kendall_test(x, y),
            'levene_median': lambda: h.levene_median([x, y, z]),
            'bartlett_variance': lambda: h.bartlett_variance([x, y, z]),
            'fligner_variance': lambda: h.fligner_variance([x, y, z]),
            'friedman_repeated': lambda: h.friedman_repeated([x, y, z]),
            'binomial_test': lambda: h.binomial_test(8, 10),
            'chi_square_independence': lambda: h.chi_square_independence([[12, 5], [3, 10]]),
            'fisher_exact': lambda: h.fisher_exact([[12, 5], [3, 10]]),
        }
        self.assertEqual(len(tests), 20)
        for name, call in tests.items():
            with self.subTest(name=name):
                result = call()
                self.assertEqual(set(result), {'statistic', 'pvalue'})
                self.assertTrue(math.isfinite(result['statistic']))
                self.assertTrue(0 <= result['pvalue'] <= 1)
        self.assertAlmostEqual(h.binomial_test(8, 10)['pvalue'], 0.109375)
        self.assertAlmostEqual(h.pearson_test([1, 2, 3, 4], [2, 4, 6, 8])['statistic'], 1)
        self.assertEqual(h.fisher_exact([[1, 0], [0, 1]])['statistic'], None)
        self.assertAlmostEqual(h.fisher_exact([[1, 0], [0, 1]])['pvalue'], 1.0)

    def test_direction_and_permutations(self):
        x, y = [1, 2, 4, 8, 12], [2, 4, 5, 10, 15]
        less = h.paired_t(x, y, 'less')
        greater = h.paired_t(x, y, 'greater')
        self.assertLess(less['pvalue'], greater['pvalue'])
        self.assertAlmostEqual(less['pvalue'] + greater['pvalue'], 1)
        self.assertAlmostEqual(h.welch_t(x, y)['pvalue'], h.welch_t(y, x)['pvalue'])
        self.assertAlmostEqual(h.chi_square_independence([[12, 5], [3, 10]])['pvalue'],
                               h.chi_square_independence([[3, 10], [12, 5]])['pvalue'])

    def test_invalid_data_and_edge_cases(self):
        cases = [lambda: h.paired_t([1, 2], [1]), lambda: h.pearson_test([1, 1, 1], [1, 2, 3]),
                 lambda: h.one_sample_t([1, float('nan')]), lambda: h.one_sample_t([1, 2], True),
                 lambda: h.welch_t([1, 2], [1, 2], alternative='sideways'),
                 lambda: h.wilcoxon_signed_rank([1, 2], [1, 2]),
                 lambda: h.shapiro_wilk([1, 2]), lambda: h.dagostino_pearson(list(range(7))),
                 lambda: h.friedman_repeated([[1, 2], [2, 3]]),
                 lambda: h.friedman_repeated([[1, 2], [1, 2, 3], [1, 2]]),
                 lambda: h.binomial_test(True, 10), lambda: h.binomial_test(4, 3),
                 lambda: h.fisher_exact([[1, 2, 3], [1, 2, 3]]),
                 lambda: h.chi_square_independence([[1, -1], [2, 3]]),
                 lambda: h.chi_square_independence([[1, True], [2, 3]]),
                 lambda: h.mann_whitney([10**400, 1], [1, 2])]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError): case()


class CorrectionTest(unittest.TestCase):
    def test_multiple_comparisons(self):
        values = [.01, .04, .03, .002]
        expected = {'bonferroni': [.04, .16, .12, .008], 'holm': [.03, .06, .06, .008],
                    'benjamini-hochberg': [.02, .04, .04, .008]}
        for method, result in expected.items():
            for actual, target in zip(h.adjust_pvalues(values, method), result):
                self.assertAlmostEqual(actual, target)
        self.assertEqual(h.adjust_pvalues([.5, .5], 'holm'), [1, 1])
        for values in ([], [-1], [float('nan')], [True], [1.1]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                h.adjust_pvalues(values, 'holm')
        with self.assertRaises(ValueError): h.adjust_pvalues([.1], 'unknown')
        with self.assertRaises(ValueError): h._sample([2**53+1, 1])
