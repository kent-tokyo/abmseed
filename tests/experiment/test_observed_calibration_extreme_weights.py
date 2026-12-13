import decimal
import math
import unittest

from tools.experiment.observed_calibration import _metrics, evaluate


class ExtremeWeightMetrics(unittest.TestCase):
    def test_very_small_weight_can_have_large_effect(self):
        rows = [{'weight': 1e308, 'residual': 0.0}, {'weight': 1e-308, 'residual': 1e308}]
        result = _metrics(rows)
        self.assertTrue(math.isclose(result['weighted_mae'], 1e-308, rel_tol=1e-14))
        self.assertTrue(math.isclose(result['weighted_rmse'], 1.0, rel_tol=1e-14))
        self.assertTrue(math.isclose(result['weighted_bias'], 1e-308, rel_tol=1e-14))

    def test_against_high_precision_reference(self):
        # Cases cross the normal/subnormal/zero boundaries of weight ratios,
        # have both signs, multiple dominant weights, and varying magnitudes.
        cases = [
            (1e308, 1e-308, 1e308), (1e308, 1e-308, -1e308),
            (1e300, 1e-200, 1e250), (1e200, 1e-150, 1e200),
            (1e150, 1e-180, 1e160), (1e100, 1e-220, 1e200),
            (1e300, 1e-20, 1e200), (1e200, 1e-110, 1e150),
            (1e308, 5e-324, 1e308), (1e-300, 5e-324, 1e200),
        ]
        with decimal.localcontext() as ctx:
            ctx.prec = 100
            for big, small, error in cases:
                for signs in (1, -1):
                    with self.subTest(big=big, small=small, error=error, signs=signs):
                        rows = [{'weight': big, 'residual': 0.0},
                                {'weight': big, 'residual': 0.0},
                                {'weight': small, 'residual': error * signs}]
                        result = _metrics(rows)
                        weights = [decimal.Decimal.from_float(r['weight']) for r in rows]
                        errors = [decimal.Decimal.from_float(r['residual']) for r in rows]
                        denominator = sum(weights)
                        mae = sum(w * abs(e) for w, e in zip(weights, errors)) / denominator
                        bias = sum(w * e for w, e in zip(weights, errors)) / denominator
                        rmse = (sum(w * e * e for w, e in zip(weights, errors)) / denominator).sqrt()
                        for key, reference in [('weighted_mae', mae), ('weighted_bias', bias), ('weighted_rmse', rmse)]:
                            expected = float(reference)
                            self.assertTrue(math.isclose(result[key], expected, rel_tol=1e-12, abs_tol=1e-323),
                                            (key, result[key], expected))

    def test_end_to_end_observed_calibration(self):
        spec = {'width': 3, 'height': 3, 'seeds': [0],
                'candidates': [{'id': 0, 'density': 100, 'threshold': 0}],
                'observations': [{'tick': 0, 'metric': 'population', 'value': 9, 'weight': 1e308},
                                 {'tick': 0, 'metric': 'population', 'value': 1e308, 'weight': 1e-308}]}
        result = evaluate(spec)['payload']['results'][0]['score']
        self.assertTrue(math.isclose(result['weighted_rmse'], 1.0, rel_tol=1e-14))
        self.assertTrue(math.isclose(result['weighted_mae'], 1e-308, rel_tol=1e-14))
        self.assertTrue(math.isclose(result['weighted_bias'], -1e-308, rel_tol=1e-14))

    def test_normal_weights_and_missing(self):
        self.assertEqual(_metrics([{'weight': 1, 'residual': 2}, {'weight': 1, 'residual': -2}]),
                         {'weighted_mae': 2, 'weighted_rmse': 2, 'weighted_bias': 0})
        self.assertIsNone(_metrics([{'weight': 1, 'residual': None}]))


if __name__ == '__main__':
    unittest.main()
