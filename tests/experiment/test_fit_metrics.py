import json
import math
import subprocess
import sys
import unittest

from tools.experiment import fit_metrics as m


class FitMetrics(unittest.TestCase):
    def test_known_error_metrics(self):
        x, y = [1,2,3], [2,2,1]
        self.assertEqual(m.residuals(x,y), [1,0,-2])
        expected = {'mean_error': -1/3, 'median_error': 0, 'mean_absolute_error': 1,
                    'median_absolute_error': 1, 'maximum_absolute_error': 2, 'mean_squared_error': 5/3,
                    'root_mean_squared_error': math.sqrt(5/3), 'error_stddev': math.sqrt(7/3),
                    'mean_absolute_percentage_error': 500/9, 'symmetric_absolute_percentage_error': 500/9,
                    'weighted_absolute_percentage_error': 50, 'huber_loss': 2/3, 'pinball_loss': .5,
                    'geometric_mean_absolute_error': 0}
        for name, result in expected.items():
            with self.subTest(name=name):
                self.assertAlmostEqual(getattr(m, name)(x,y), result)
        self.assertAlmostEqual(m.mean_squared_log_error([0,3],[0,1]), math.log(2)**2/2)
        self.assertAlmostEqual(m.root_mean_squared_log_error([0,3],[0,1]), math.log(2)/math.sqrt(2))

    def test_goodness_and_correlations(self):
        x, y = [1,2,3], [2,2,1]
        expected = {'coefficient_of_determination': -1.5, 'explained_variance': -4/3,
                    'pearson_correlation': -math.sqrt(3)/2, 'spearman_correlation': -math.sqrt(3)/2,
                    'kendall_tau_b': -2/math.sqrt(6), 'concordance_correlation': -2/3,
                    'index_of_agreement': 0, 'relative_absolute_error': 1.5, 'relative_squared_error': 2.5}
        for name, result in expected.items():
            with self.subTest(name=name):
                self.assertAlmostEqual(getattr(m, name)(x,y), result)
        self.assertAlmostEqual(m.geometric_mean_absolute_error([0,0,0],[1,2,8]), 16**(1/3))

    def test_missing_and_undefined(self):
        x, y = [None, 1, 2, None], [1, None, 4, None]
        self.assertEqual(m.coverage(x,y), {'total':4,'valid':1,'excluded':3,'observed_missing':2,
                                         'predicted_missing':2,'both_missing':1})
        self.assertEqual(m.mean_error(x,y), 2)
        for name in ('mean_error','median_error','mean_absolute_error','median_absolute_error','maximum_absolute_error',
                     'mean_squared_error','root_mean_squared_error','error_stddev','huber_loss','pinball_loss',
                     'coefficient_of_determination','pearson_correlation','spearman_correlation','kendall_tau_b',
                     'concordance_correlation','index_of_agreement','relative_absolute_error','relative_squared_error'):
            with self.subTest(name=name):
                self.assertIsNone(getattr(m,name)([None],[1]))
        self.assertIsNone(m.mean_absolute_percentage_error([0,1],[0,1]))
        self.assertEqual(m.symmetric_absolute_percentage_error([0,1],[0,1]), 0)
        self.assertIsNone(m.weighted_absolute_percentage_error([0],[1]))
        self.assertIsNone(m.pearson_correlation([1,1],[1,2]))
        self.assertIsNone(m.coefficient_of_determination([1,1],[1,1]))
        self.assertIsNone(m.index_of_agreement([1,1],[1,1]))
        with self.assertRaises(ValueError): m.mean_squared_log_error([-1],[0])

    def test_large_offsets_and_tiny_variation(self):
        x = [10**16, 10**16 + 2, 10**16 + 4, 10**16 + 6]
        y = [0,2,4,6]
        self.assertAlmostEqual(m.pearson_correlation(x,y), 1)
        self.assertAlmostEqual(m.spearman_correlation(x,y), 1)
        self.assertAlmostEqual(m.pearson_correlation([0,1e-200,2e-200], [0,2e-200,4e-200]), 1)
        self.assertAlmostEqual(m.coefficient_of_determination([0,1e-200,2e-200], [0,2e-200,4e-200]), -1.5)
        self.assertAlmostEqual(m.concordance_correlation(x,x), 1)
        self.assertAlmostEqual(m.index_of_agreement(x,x), 1)

    def test_validation_and_boundaries(self):
        for x,y in [([True],[1]), ([1],[float('nan')]), ([1],[10**400]), ([2**53+1],[1]), ([1],[]),
                    ([None],[float('inf')]), ([1],['2'])]:
            with self.subTest(x=x,y=y), self.assertRaises(ValueError): m.mean_error(x,y)
        with self.assertRaises(ValueError): m.huber_loss([1],[1],delta=0)
        with self.assertRaises(ValueError): m.pinball_loss([1],[1],quantile=1)
        with self.assertRaises(ValueError): m.kendall_tau_b(list(range(2001)),list(range(2001)))
        self.assertIsNone(m.relative_absolute_error([0,5e-324],[1e100,1e100]))
        self.assertIsNone(m.mean_absolute_percentage_error([1e-208,1e-208],[1e100,1e100]))

    def test_error_aggregates_use_only_complete_pairs(self):
        observed = [None, 4, 9, 3]
        predicted = [5, 1, None, 7]
        expected = {'residuals': [-3, 4], 'mean_error': .5, 'median_error': .5,
                    'mean_absolute_error': 3.5, 'median_absolute_error': 3.5,
                    'maximum_absolute_error': 4, 'mean_squared_error': 12.5,
                    'root_mean_squared_error': math.sqrt(12.5), 'error_stddev': 7 / math.sqrt(2)}
        for name, value in expected.items():
            with self.subTest(name=name):
                actual = getattr(m, name)(observed, predicted)
                if isinstance(value, list):
                    self.assertEqual(actual, value)
                else:
                    self.assertAlmostEqual(actual, value)
                with self.assertRaises(ValueError):
                    getattr(m, name)([None], [float('nan')])
        self.assertIsNone(m.error_stddev([None, 1], [2, 3]))

    def test_all_cli_operations_and_strict_json(self):
        for name in m._NAMES:
            with self.subTest(name=name):
                result = subprocess.run([sys.executable,'-m','tools.experiment.fit_metrics',name.replace('_','-')],
                                        input=json.dumps({'observed':[1,2,3],'predicted':[1,2,4]}),
                                        text=True,capture_output=True,check=True)
                json.loads(result.stdout)
        result = subprocess.run([sys.executable,'-m','tools.experiment.fit_metrics','mean-error'],
                                input='{"observed":[],"observed":[],"predicted":[]}',text=True,capture_output=True)
        self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
