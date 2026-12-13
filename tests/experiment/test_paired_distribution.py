import csv
import io
import json
import math
import subprocess
import sys
import unittest

from tools.experiment import paired_distribution as d


def holdout(left, right):
    seeds = [str(i) for i in range(len(left))]
    def candidate(index, values):
        return {'index': index, 'outcomes': [{'seed': seed, 'statistics': {'same_neighbor_share': value}}
                                              for seed, value in zip(seeds, values)]}
    return {'seeds': seeds, 'candidates': [candidate(0, left), candidate(1, right)]}


class PairedDistribution(unittest.TestCase):
    def test_known_distribution_and_diagnostics(self):
        data = holdout([1, .75, .5, .25, 0], [0, .25, .5, .75, 1])
        r = d.report(data, 0, 1, bins=4, seed=4, resamples=50)
        m = r['moments']
        expected = {'mean': 0, 'median': 0, 'minimum': -1, 'maximum': 1, 'q05': -.9,
                    'q25': -.5, 'q75': .5, 'q95': .9, 'iqr': 1,
                    'population_stddev': math.sqrt(.5), 'sample_stddev': math.sqrt(.625),
                    'standard_error': math.sqrt(.125), 'median_absolute_deviation': .5,
                    'mean_absolute_deviation': .6, 'mean_absolute_difference': .6,
                    'root_mean_square_difference': math.sqrt(.5), 'skewness': 0, 'excess_kurtosis': -1.3}
        for key, value in expected.items():
            self.assertAlmostEqual(m[key], value, msg=key)
        self.assertIsNone(m['coefficient_of_variation'])
        self.assertEqual(r['signs'], {'positive': 2, 'negative': 2, 'zero': 1,
                                       'positive_fraction': .4, 'negative_fraction': .4, 'zero_fraction': .2})
        self.assertEqual([x['count'] for x in r['histogram']], [1, 1, 1, 2])
        self.assertEqual(r['ecdf'][-1]['fraction'], 1)
        self.assertAlmostEqual(r['serial']['lag1_correlation'], 1)
        self.assertEqual(r['running'][-1]['mean_so_far'], 0)
        self.assertAlmostEqual(r['half_mean_shift'], 1.25)
        self.assertEqual(r, d.report(data, 0, 1, bins=4, seed=4, resamples=50))

    def test_missing_breaks_lag_and_all_missing(self):
        data = holdout([0, None, .5, .5], [.5, .5, None, .5])
        r = d.report(data, 0, 1, resamples=4)
        self.assertEqual((r['valid'], r['excluded'], r['baseline_missing'], r['treatment_missing']), (2, 2, 1, 1))
        self.assertEqual(r['serial'], {'adjacent_valid_pairs': 0, 'lag1_correlation': None})
        self.assertEqual([x['valid_so_far'] for x in r['running']], [1, 1, 1, 2])
        empty = d.report(holdout([None], [None]), 0, 1, resamples=1)
        self.assertIsNone(empty['moments']['mean'])
        self.assertIsNone(empty['bootstrap']['lower'])
        self.assertEqual(empty['both_missing'], 1)
        self.assertEqual(empty['ecdf'], [])
        self.assertTrue(all(item['fraction'] is None for item in empty['histogram']))

    def test_constant_ties_and_bootstrap(self):
        r = d.report(holdout([.2]*4, [.4]*4), 0, 1, seed=100, resamples=20)
        self.assertEqual(r['bootstrap']['lower'], .2)
        self.assertEqual(r['bootstrap']['upper'], .2)
        self.assertEqual(len(r['ecdf']), 1)
        self.assertIsNone(r['serial']['lag1_correlation'])
        self.assertIsNone(r['moments']['skewness'])
        self.assertEqual(r['moments']['sample_stddev'], 0)

    def test_input_validation(self):
        data = holdout([0], [1])
        for kwargs in ({'bins': 0}, {'bins': True}, {'seed': -1}, {'seed': True},
                       {'resamples': 0}, {'resamples': 100001}, {'confidence': 1}, {'confidence': float('nan')}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                d.report(data, 0, 1, **kwargs)
        with self.assertRaises(ValueError):
            d.report(holdout([0, 0], [1, 1]), 0, 1, resamples=100_000_000)
        bad = holdout([0], [2])
        with self.assertRaises(ValueError):
            d.report(bad, 0, 1)
        with self.assertRaises(ValueError):
            d.report(holdout([0]*101, [1]*101), 0, 1, resamples=100_000)

    def test_precision_and_csv_cli(self):
        values = [1.0, 1e-16, -1.0]
        rows = [{'seed': str(i), 'difference': v} for i, v in enumerate(values)]
        self.assertAlmostEqual(d._running(rows)[-1]['mean_so_far'], 1e-16 / 3)
        spec = {'holdout': holdout([0, 1], [1, 0]), 'baseline_index': 0, 'treatment_index': 1, 'resamples': 5}
        for command in ('report', 'running-csv'):
            result = subprocess.run([sys.executable, '-m', 'tools.experiment.paired_distribution', command],
                                    input=json.dumps(spec), text=True, capture_output=True, check=True)
            if command == 'report':
                self.assertEqual(json.loads(result.stdout)['valid'], 2)
            else:
                self.assertEqual(len(list(csv.DictReader(io.StringIO(result.stdout)))), 2)


if __name__ == '__main__':
    unittest.main()
