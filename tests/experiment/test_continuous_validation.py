import csv
import io
import json
import math
import random
import statistics
import unittest

from tools.experiment.continuous_validation import evaluate, metrics_csv


class ContinuousValidationTests(unittest.TestCase):
    def test_numeric_reference(self):
        result = evaluate([1, 2, 3], [2, 3, 5], tolerance=1)
        scores = result['scores']
        self.assertEqual(result['pairs'], 3)
        self.assertEqual(len(scores), 26)
        expected = {
            'mean_observed': 2, 'mean_predicted': 10 / 3, 'bias': 4 / 3,
            'mae': 4 / 3, 'mse': 2, 'rmse': math.sqrt(2),
            'median_absolute_error': 1, 'maximum_absolute_error': 2,
            'p90_absolute_error': 2, 'mape_percent': (1 + .5 + 2 / 3) * 100 / 3,
            'smape_percent': (2 / 3 + 2 / 5 + 4 / 8) * 100 / 3,
            'wape_percent': 400 / 6, 'r_squared': -2,
            'pearson_correlation': 3 / math.sqrt(28 / 3),
            'spearman_correlation': 1, 'explained_variance': 2 / 3,
            'nrmse_range': math.sqrt(2) / 2, 'nrmse_absolute_mean': math.sqrt(2) / 2,
            'relative_bias_percent': 400 / 6, 'index_of_agreement': 1 - 6 / 18,
            'concordance_correlation': 1 / 2, 'tolerance_coverage': 2 / 3,
        }
        for key, value in expected.items():
            with self.subTest(metric=key): self.assertAlmostEqual(scores[key], value, places=12)
        r = scores['pearson_correlation']
        alpha = math.sqrt((14 / 9) / (2 / 3))
        beta = 5 / 3
        self.assertAlmostEqual(scores['kling_gupta_efficiency'], 1 - math.sqrt((r - 1)**2 + (alpha - 1)**2 + (beta - 1)**2))
        self.assertAlmostEqual(sum(scores[k] for k in ['mse_bias_fraction', 'mse_variance_fraction', 'mse_covariance_fraction']), 1)

    def test_perfect_predictions(self):
        scores = evaluate([1, 2, 3], [1, 2, 3], tolerance=0)['scores']
        for key in ['bias', 'mae', 'mse', 'rmse', 'median_absolute_error', 'maximum_absolute_error', 'p90_absolute_error', 'mape_percent', 'smape_percent', 'wape_percent', 'nrmse_range', 'nrmse_absolute_mean', 'relative_bias_percent']:
            self.assertEqual(scores[key], 0, key)
        for key in ['r_squared', 'pearson_correlation', 'spearman_correlation', 'explained_variance', 'index_of_agreement', 'concordance_correlation', 'kling_gupta_efficiency', 'tolerance_coverage']:
            self.assertEqual(scores[key], 1, key)
        for key in ['mse_bias_fraction', 'mse_variance_fraction', 'mse_covariance_fraction']:
            self.assertIsNone(scores[key])

    def test_zeros_and_constant_cases_are_explicit(self):
        scores = evaluate([0, 0], [0, 0])['scores']
        for key in ['mape_percent', 'wape_percent', 'r_squared', 'pearson_correlation', 'spearman_correlation', 'explained_variance', 'nrmse_range', 'nrmse_absolute_mean', 'relative_bias_percent', 'index_of_agreement', 'concordance_correlation', 'kling_gupta_efficiency', 'tolerance_coverage']:
            self.assertIsNone(scores[key], key)
        self.assertEqual(scores['smape_percent'], 0)
        scores = evaluate([0, 1], [0, 2])['scores']
        self.assertIsNone(scores['mape_percent'])
        self.assertAlmostEqual(scores['smape_percent'], 100 / 3)
        self.assertEqual(scores['wape_percent'], 100)

    def test_tied_spearman_rank_and_reverse_direction(self):
        scores = evaluate([1, 1, 2, 3], [4, 4, 2, 1])['scores']
        self.assertEqual(scores['spearman_correlation'], -1)
        self.assertLess(scores['pearson_correlation'], 0)

    def test_offset_stability(self):
        observed = [10**16 + i for i in (0, 2, 4, 6)]
        predicted = [i for i in (0, 2, 4, 6)]
        scores = evaluate(observed, predicted)['scores']
        self.assertEqual(scores['pearson_correlation'], 1)
        self.assertEqual(scores['spearman_correlation'], 1)
        self.assertEqual(scores['bias'], -1e16)

    def test_exact_integer_variation_near_magnitude_limit(self):
        observed = [10**100 - i for i in (3, 2, 1, 0)]
        scores = evaluate(observed, [0, 1, 2, 3])['scores']
        self.assertEqual(scores['pearson_correlation'], 1)
        self.assertEqual(scores['nrmse_range'], 1e100 / 3)

    def test_underflow_and_large_ratios_are_not_silently_zero_or_infinite(self):
        scores = evaluate([0.0, 0.0], [5e-324, 5e-324])['scores']
        self.assertEqual(scores['rmse'], 5e-324)
        self.assertIsNone(scores['mse'])
        scores = evaluate([0, 5e-324], [1e100, 1e100])['scores']
        self.assertIsNone(scores['r_squared'])
        self.assertTrue(all(value is None or math.isfinite(value) for value in scores.values()))
        json.dumps(scores, allow_nan=False)

    def test_negative_observations_and_decomposition_constant_prediction(self):
        scores = evaluate([-2, -1], [0, 0])['scores']
        self.assertEqual(scores['relative_bias_percent'], -100)
        self.assertEqual(scores['wape_percent'], 100)
        self.assertIsNone(scores['pearson_correlation'])
        self.assertAlmostEqual(sum(scores[k] for k in ['mse_bias_fraction', 'mse_variance_fraction', 'mse_covariance_fraction']), 1)

    def test_validation_rejects_invalid_data_and_tolerance(self):
        for obs, pred in [([], []), ([1], [1, 2]), ([1], [float('nan')]), ([1], [float('inf')]), ([True], [1]), ([1], ['2']), ([10**101], [1]), ([10**100 + 1], [1]), ([1] * 10001, [1] * 10001)]:
            with self.subTest(obs=obs[:2]), self.assertRaises(ValueError): evaluate(obs, pred)
        for tol in [-1, True, float('nan')]:
            with self.subTest(tolerance=tol), self.assertRaises(ValueError): evaluate([1], [2], tolerance=tol)

    def test_csv_output_and_untrusted_reports(self):
        report = evaluate([0, 1], [0, 2])
        rows = list(csv.DictReader(io.StringIO(metrics_csv(report))))
        self.assertEqual(len(rows), 26)
        self.assertEqual(next(x for x in rows if x['metric'] == 'mape_percent')['value'], '')
        report['scores']['=cmd'] = 1
        with self.assertRaises(ValueError): metrics_csv(report)
        del report['scores']['=cmd']
        report['scores']['mae'] = '=cmd'
        with self.assertRaises(ValueError): metrics_csv(report)

    def test_random_pearson_matches_standard_library(self):
        rng = random.Random(2481)
        for _ in range(100):
            observed = [rng.uniform(-1e6, 1e6) for _ in range(20)]
            predicted = [rng.uniform(-1e6, 1e6) for _ in range(20)]
            self.assertAlmostEqual(evaluate(observed, predicted)['scores']['pearson_correlation'], statistics.correlation(observed, predicted), places=14)

    def test_p90_uses_nearest_rank_and_tolerance_is_inclusive(self):
        scores = evaluate([0] * 10, list(range(10)), tolerance=8)['scores']
        self.assertEqual(scores['p90_absolute_error'], 8)
        self.assertEqual(scores['tolerance_coverage'], .9)


if __name__ == '__main__': unittest.main()
