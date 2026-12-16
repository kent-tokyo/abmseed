import math
import random
import unittest

from abmseed import timeseries as t


class PythonTimeseriesTests(unittest.TestCase):
    def test_01_lag(self):
        self.assertEqual(t.lag([1, 2, 3]), [None, 1, 2])
        self.assertEqual(t.lag([1, 2, 3], 2, fill=0), [0, 0, 1])
        self.assertEqual(t.lag([1, 2], 0), [1, 2])

    def test_02_lead(self):
        self.assertEqual(t.lead([1, 2, 3]), [2, 3, None])
        self.assertEqual(t.lead([1, 2, 3], 2, fill=0), [3, 0, 0])
        self.assertEqual(t.lead([1, 2], 0), [1, 2])

    def test_03_difference(self):
        self.assertEqual(t.difference([1, 3, 6]), [None, 2, 3])
        self.assertEqual(t.difference([1, 3, 6], 2), [None, None, 5])

    def test_04_nth_difference(self):
        self.assertEqual(t.nth_difference([1, 4, 9, 16], 2), [None, None, 2, 2])
        self.assertEqual(t.nth_difference([1, 2], 4), [None, None])

    def test_05_percent_change(self):
        self.assertEqual(t.percent_change([2, 3, 0, 1]), [None, 50, -100, None])
        self.assertEqual(t.percent_change([-2, -1]), [None, -50])

    def test_06_log_returns(self):
        result = t.log_returns([1, math.e, 0, 4, 8])
        self.assertIsNone(result[0])
        self.assertAlmostEqual(result[1], 1)
        self.assertIsNone(result[2])
        self.assertIsNone(result[3])
        self.assertAlmostEqual(result[4], math.log(2))

    def test_07_cumulative_sum(self):
        self.assertEqual(t.cumulative_sum([1, 2, -4]), [1, 3, -1])
        self.assertEqual(t.cumulative_sum([1e16, 1, -1e16])[-1], 1)

    def test_08_cumulative_product(self):
        self.assertEqual(t.cumulative_product([2, 3, -1, 0]), [2, 6, -6, 0])
        result = t.cumulative_product([1e100, 1e100, 1e100, 1e100, 0])
        self.assertIsNone(result[3])
        self.assertEqual(result[4], 0)

    def test_09_expanding_mean(self):
        self.assertEqual(t.expanding_mean([1, 3, 5]), [1, 2, 3])

    def test_10_rolling_sum(self): self.assertEqual(t.rolling_sum([1, 2, 3, 4], 2), [None, 3, 5, 7])
    def test_11_rolling_mean(self): self.assertEqual(t.rolling_mean([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])
    def test_12_rolling_variance(self):
        self.assertEqual(t.rolling_variance([1, 2, 3, 4], 2), [None, .25, .25, .25])
        self.assertEqual(t.rolling_variance([1, 2, 3], 2, ddof=1), [None, .5, .5])
        self.assertEqual(t.rolling_variance([1, 2], 1, ddof=1), [None, None])
    def test_13_rolling_std(self): self.assertEqual(t.rolling_std([1, 2, 3], 2), [None, .5, .5])
    def test_14_rolling_min(self): self.assertEqual(t.rolling_min([3, 1, 2], 2), [None, 1, 1])
    def test_15_rolling_max(self): self.assertEqual(t.rolling_max([3, 1, 2], 2), [None, 3, 2])
    def test_16_rolling_median(self): self.assertEqual(t.rolling_median([3, 1, 2, 4], 2), [None, 2, 1.5, 3])
    def test_17_rolling_quantile(self): self.assertEqual(t.rolling_quantile([0, 2, 4, 6], 3, .25), [None, None, 1, 3])

    def test_18_exponential_moving_average(self):
        self.assertEqual(t.exponential_moving_average([2, 4, 8], .5), [2, 3, 5.5])
        self.assertEqual(t.exponential_moving_average([2, 4, 8], 1), [2, 4, 8])

    def test_19_autocovariance(self):
        self.assertAlmostEqual(t.autocovariance([1, 2, 3], 0), 2 / 3)
        self.assertAlmostEqual(t.autocovariance([1, 2, 3], 2), -1 / 3)
        self.assertEqual(t.autocovariance([1, 2, 3], 2, adjusted=True), -1)

    def test_20_autocorrelation(self):
        self.assertEqual(t.autocorrelation([1, 2, 3], 2), -.5)
        self.assertEqual(t.autocorrelation([1, 2, 3], 2, adjusted=True), -1.5)
        self.assertIsNone(t.autocorrelation([2, 2, 2], 1))

    def test_21_cross_correlation(self):
        self.assertEqual(t.cross_correlation([1, 2, 3], [100, 1, 2], 1), 1)
        self.assertIsNone(t.cross_correlation([1, 2, 3], [1, 1, 1], 0))
        self.assertIsNone(t.cross_correlation([1, 2, 3], [1, 2, 3], 2))

    def test_22_zscore(self):
        result = t.zscore([1, 2, 3])
        self.assertAlmostEqual(result[0], -math.sqrt(1.5))
        self.assertEqual(result[1], 0)
        self.assertAlmostEqual(result[2], math.sqrt(1.5))
        self.assertEqual(t.zscore([1, 1]), [None, None])
        self.assertEqual(t.zscore([1], ddof=1), [None])

    def test_23_minmax_scale(self):
        self.assertEqual(t.minmax_scale([4, 2, 6]), [.5, 0, 1])
        self.assertEqual(t.minmax_scale([1, 1]), [None, None])

    def test_24_linear_trend(self):
        self.assertEqual(t.linear_trend([1, 3, 5]), {'intercept': 1, 'slope': 2})
        with self.assertRaises(ValueError): t.linear_trend([1])

    def test_25_detrend_linear(self):
        values = t.detrend_linear([1, 4, 5])
        for actual, expected in zip(values, [-1/3, 2/3, -1/3]):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(t.detrend_linear([1, 3, 5]), [0, 0, 0])

    def test_large_offset_and_small_variance(self):
        values = [10**16, 10**16 + 2, 10**16 + 4]
        self.assertEqual(t.difference(values), [None, 2, 2])
        self.assertEqual(t.rolling_variance(values, 3, ddof=1), [None, None, 4])
        self.assertAlmostEqual(t.log_returns(values)[1], math.log1p(2e-16))
        self.assertEqual(t.linear_trend(values)['slope'], 2)

    def test_extreme_underflow_is_not_silently_zero(self):
        self.assertEqual(t.cumulative_product([5e-324, .1, 0]), [5e-324, None, 0])
        self.assertIsNone(t.rolling_variance([0, 5e-324], 2)[1])
        self.assertEqual(t.rolling_std([0, 1e-323], 2)[1], 5e-324)

    def test_inputs_remain_unchanged(self):
        values = [3, 1, 2]
        t.rolling_median(values, 2)
        self.assertEqual(values, [3, 1, 2])

    def test_invalid_inputs_and_work_limits(self):
        calls = [lambda: t.lag([], 0), lambda: t.lag([1], True), lambda: t.lead([1], 2),
                 lambda: t.difference([1], 0), lambda: t.nth_difference([1], 11),
                 lambda: t.percent_change([1, None]), lambda: t.cumulative_sum([float('nan')]),
                 lambda: t.cumulative_sum([float('inf')]), lambda: t.cumulative_sum([2**53 + 1]),
                 lambda: t.cumulative_sum([True]), lambda: t.cumulative_sum([1]*10001),
                 lambda: t.rolling_mean([1, 2], 0), lambda: t.rolling_mean([1]*10000, 5000),
                 lambda: t.rolling_variance([1, 2], 1, ddof=2), lambda: t.rolling_quantile([1, 2], 1, 1.1),
                 lambda: t.exponential_moving_average([1], 0), lambda: t.autocorrelation([1], 1),
                 lambda: t.autocovariance([1], adjusted=1), lambda: t.cross_correlation([1, 2], [1], 0),
                 lambda: t.minmax_scale([1e101])]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_optional_numpy_reference(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('numpy is not installed')
        rng = random.Random(91)
        for _ in range(30):
            values = [rng.uniform(-20, 20) for _ in range(20)]
            window = 5
            actual_mean = t.rolling_mean(values, window)
            actual_var = t.rolling_variance(values, window, ddof=1)
            for i in range(window - 1, len(values)):
                sample = values[i-window+1:i+1]
                self.assertAlmostEqual(actual_mean[i], float(np.mean(sample)), places=12)
                self.assertAlmostEqual(actual_var[i], float(np.var(sample, ddof=1)), places=11)
            self.assertAlmostEqual(t.cross_correlation(values, list(reversed(values))), float(np.corrcoef(values, list(reversed(values)))[0, 1]), places=13)


if __name__ == '__main__': unittest.main()
