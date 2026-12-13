import unittest

from tools.experiment import (exchange_experiment, market_experiment, network_sir,
                              observed_calibration, paired_metric_series, sobol_sensitivity)


class SharedU64Tests(unittest.TestCase):
    def test_all_callers_preserve_boundaries(self):
        parsers = [lambda value, m=m: m._u64(value, 'seed')
                   for m in (exchange_experiment, market_experiment)]
        parsers += [m._u64 for m in (network_sir, observed_calibration,
                                     paired_metric_series, sobol_sensitivity)]
        for parse in parsers:
            for value in (0, '0', 2**64 - 1, str(2**64 - 1)):
                with self.subTest(parser=parse, value=value):
                    self.assertEqual(parse(value), str(value))
            for value in (True, -1, 2**64, '00', '-1', '１２', '', 1.0, None):
                with self.subTest(parser=parse, value=value):
                    with self.assertRaises(ValueError):
                        parse(value)
