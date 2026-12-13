import json
import math
import subprocess
import sys
import unittest

from tools.experiment import series_analysis as a


def rows(ticks, values):
    return [{'tick': t, 'value': v} for t, v in zip(ticks, values)]


def values(result):
    return [x['value'] for x in result]


class SeriesAnalysis(unittest.TestCase):
    def test_lag_changes_sums_and_means(self):
        s = rows([0, 2, 4, 7], [1, 3, None, 7])
        self.assertEqual(values(a.lag(s)), [None, 1, 3, None])
        self.assertEqual(values(a.difference(s)), [None, 2, None, None])
        self.assertEqual(values(a.percent_change(s)), [None, 200, None, None])
        self.assertEqual(values(a.cumulative_sum(s)), [1, 4, None, 11])
        self.assertEqual(values(a.running_mean(s)), [1, 2, None, 11/3])
        self.assertEqual(values(a.exponential_mean(s, .5)), [1, 2, None, 4.5])
        self.assertEqual(values(a.percent_change(rows([0,1,2], [0, 1e-320, 1e100]))), [None, None, None])
        self.assertAlmostEqual(values(a.cumulative_sum(rows([0,1,2],[1,1e-16,-1])))[-1], 1e-16)

    def test_rolling_and_scaling(self):
        s = rows([0, 2, 4, 7], [1, 3, None, 7])
        self.assertEqual(values(a.rolling_mean(s, 2)), [1, 2, 3, 7])
        self.assertEqual(values(a.rolling_mean(s, 2, 2)), [None, 2, None, None])
        self.assertEqual(values(a.rolling_min(s, 3)), [1, 1, 1, 3])
        self.assertEqual(values(a.rolling_max(s, 3)), [1, 3, 3, 7])
        self.assertEqual(values(a.rolling_stddev(s, 2)), [None, math.sqrt(2), None, None])
        self.assertEqual(values(a.minmax(s)), [0, 1/3, None, 1])
        z = values(a.zscore(rows([0, 1, 2], [-1, 0, 1])))
        self.assertAlmostEqual(z[0], -math.sqrt(1.5))
        self.assertEqual(z[1], 0)
        self.assertEqual(values(a.zscore(rows([0,1], [3,3]))), [None, None])

    def test_fill_resample_derivative_integral(self):
        s = rows([0, 2, 3, 6, 8], [None, 2, None, 6, None])
        self.assertEqual(values(a.interpolate(s)), [None, 2, 3, 6, None])
        self.assertEqual(values(a.forward_fill(s, 2)), [None, 2, 2, 6, 6])
        self.assertEqual(values(a.backward_fill(s, 3)), [2, 2, 6, 6, None])
        self.assertEqual(values(a.resample_last(s, [1, 2, 3, 4, 6, 9], 2)), [None, 2, None, None, 6, None])
        r = rows([0, 2, 5, 6, 8], [1, 3, None, 5, 7])
        self.assertEqual(values(a.derivative(r)), [None, 1, None, None, 1])
        self.assertEqual(values(a.cumulative_integral(r)), [0, 4, None, 4, 16])

    def test_events_trend_and_autocorrelation(self):
        s = rows([0, 1, 2, 4, 5, 6, 8], [0, 2, 0, None, 3, 1, 4])
        self.assertEqual(a.crossings(s, 1), [{'previous_tick': 0, 'tick': 1, 'direction': 'up'},
                                            {'previous_tick': 1, 'tick': 2, 'direction': 'down'},
                                            {'previous_tick': 5, 'tick': 6, 'direction': 'down'}])
        self.assertEqual(a.peaks(s), [{'tick': 1, 'value': 2}])
        self.assertEqual(a.troughs(s), [{'tick': 6, 'value': 1}])
        self.assertEqual(a.first_passage(s, 3), {'tick': 5, 'value': 3})
        self.assertEqual(a.longest_run(s, 1), {'start_tick': 5, 'end_tick': 8, 'count': 3})
        linear = rows([2, 4, 8], [5, 9, 17])
        self.assertEqual(a.linear_trend(linear), {'slope': 2, 'intercept': 1, 'count': 3})
        self.assertAlmostEqual(a.autocorrelation(rows([0,1,2,3], [0,1,2,3])), 1)
        self.assertAlmostEqual(a.autocorrelation(rows([0,1,2,3], [0,1e-200,2e-200,3e-200])), 1)
        self.assertIsNone(a.autocorrelation(rows([0,1,2], [1,1,1])))

    def test_validation(self):
        for s in (rows([0,0],[1,2]), rows([1,0],[1,2]), rows([0],[True]), rows([0],[float('nan')]),
                  [{'tick':True,'value':1}], [{'tick':0,'value':1,'extra':2}]):
            with self.subTest(s=s), self.assertRaises(ValueError):
                a.lag(s)
        with self.assertRaises(ValueError): a.rolling_stddev(rows([0],[1]), 1)
        with self.assertRaises(ValueError): a.rolling_mean(rows(range(2000), [1]*2000), 2000)
        with self.assertRaises(ValueError): a.resample_last([], [1,1], 1)
        with self.assertRaises(ValueError): a.crossings([], 0, 'wrong')
        self.assertEqual(a.peaks([]), [])
        self.assertIsNone(a.linear_trend(rows([1],[2])))

    def test_shift_fill_and_threshold_boundaries(self):
        s = rows([0, 3, 4, 9, 12], [None, 2, None, 2, None])
        self.assertEqual(values(a.lag(s, 0)), [None, 2, None, 2, None])
        self.assertEqual(values(a.difference(s, 2)), [None, None, None, 0, None])
        self.assertEqual(values(a.percent_change(s, 2)), [None, None, None, 0, None])
        self.assertEqual(values(a.forward_fill(s, 3)), [None, 2, 2, 2, 2])
        self.assertEqual(values(a.backward_fill(s, 3)), [2, 2, None, 2, None])
        self.assertEqual(a.first_passage(s, 2, 'below'), {'tick': 3, 'value': 2})
        self.assertEqual(a.longest_run(s, 2, 'below'), {'start_tick': 3, 'end_tick': 3, 'count': 1})
        for operation in (a.first_passage, a.longest_run):
            with self.subTest(operation=operation.__name__):
                with self.assertRaisesRegex(ValueError, 'direction must be above or below'):
                    operation(s, 2, 'invalid')

    def test_all_cli_operations_and_strict_json(self):
        s = rows([0, 1, 2, 3], [0, 2, 1, 4])
        args = {'rolling_mean': {'window':2}, 'rolling_stddev': {'window':2}, 'rolling_min': {'window':2},
                'rolling_max': {'window':2}, 'exponential_mean': {'alpha':.5},
                'forward_fill': {'max_gap':2}, 'backward_fill': {'max_gap':2},
                'resample_last': {'ticks':[0,2], 'max_gap':1}, 'crossings': {'threshold':1},
                'first_passage': {'threshold':1}, 'longest_run': {'threshold':1}}
        for name in a._NAMES:
            with self.subTest(name=name):
                request = {'series': s, **args.get(name, {})}
                p = subprocess.run([sys.executable, '-m', 'tools.experiment.series_analysis', name.replace('_','-')],
                                   input=json.dumps(request), text=True, capture_output=True, check=True)
                json.loads(p.stdout)
        p = subprocess.run([sys.executable, '-m', 'tools.experiment.series_analysis', 'lag'],
                           input='{"series":[],"series":[]}', text=True, capture_output=True)
        self.assertNotEqual(p.returncode, 0)


if __name__ == '__main__':
    unittest.main()
