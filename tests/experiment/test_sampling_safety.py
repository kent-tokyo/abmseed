import math
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.quantile_utils import linear_quantile
from tools.experiment.wealth_indicators import median_absolute_deviation


class SamplingSafetyTest(unittest.TestCase):
    def test_interpolation_across_extreme_signs(self):
        self.assertEqual(linear_quantile([-1e308, 1e308], 0.5), 0.0)
        self.assertEqual(linear_quantile([-1e308, 1e308], 0), -1e308)
        self.assertEqual(linear_quantile([-1e308, 1e308], 1), 1e308)
        self.assertTrue(math.isfinite(linear_quantile([-1e308, 1e308], .25)))
        self.assertAlmostEqual(linear_quantile([1e-310, 3e-310], .5), 2e-310)

    def test_sampling_rejects_excessive_design_before_allocation(self):
        spec = {'samples': 2**53, 'seed': 1, 'dimensions': [{'name': 'x', 'lower': 0, 'upper': 1}]}
        with self.assertRaisesRegex(ValueError, 'one million'):
            design(spec)
        spec['samples'] = 500001
        spec['dimensions'].append({'name': 'y', 'lower': 0, 'upper': 1})
        with self.assertRaisesRegex(ValueError, 'one million'):
            design(spec)

    def test_wealth_median_absolute_deviation_preserves_half_integer_midpoint(self):
        base = 2**53 - 10
        self.assertEqual(median_absolute_deviation([base, base, base+3, base+4]), 1.5)
        self.assertEqual(median_absolute_deviation([0, 1, 3]), 1.0)
