import copy
import csv
import io
import json
import math
import random
import unittest

from tools.experiment import ensemble_validation as e


def case(y, xs): return {'observed': y, 'members': xs}


class EnsembleValidationTests(unittest.TestCase):
    def test_hand_calculated_scores(self):
        report = e.evaluate([case(1, [0, 2])], quantiles=[.5], intervals=[.5])
        row = report['cases'][0]
        self.assertEqual(row['mean'], 1)
        self.assertEqual(row['error'], 0)
        self.assertEqual(row['absolute_error'], 0)
        self.assertEqual(row['squared_error'], 0)
        self.assertEqual(row['population_spread'], 1)
        self.assertAlmostEqual(row['sample_spread'], math.sqrt(2))
        self.assertEqual(row['crps'], .5)
        self.assertEqual(row['fair_crps'], 0)
        self.assertEqual(row['quantiles'][0], {'level': .5, 'value': 1, 'pinball_loss': 0})
        self.assertEqual(row['intervals'][0], {'level': .5, 'lower': .5, 'upper': 1.5,
                                              'width': 1, 'covered': True, 'below': False,
                                              'above': False, 'interval_score': 1})

    def test_interval_score_outside_both_tails(self):
        rows = e.evaluate([case(3, [0, 2]), case(-1, [0, 2])], intervals=[.5])['cases']
        self.assertEqual(rows[0]['intervals'][0]['interval_score'], 7)
        self.assertTrue(rows[0]['intervals'][0]['above'])
        self.assertEqual(rows[1]['intervals'][0]['interval_score'], 7)
        self.assertTrue(rows[1]['intervals'][0]['below'])

    def test_interval_coverage_includes_bounds(self):
        row = e.evaluate([case(.5, [0, 2]), case(1.5, [0, 2])], intervals=[.5])
        self.assertEqual(row['summary']['intervals'][0]['coverage'], 1)
        self.assertEqual(row['summary']['intervals'][0]['coverage_gap'], .5)

    def test_interval_summary(self):
        summary = e.evaluate([case(-1, [0, 2]), case(1, [0, 2]), case(3, [0, 2])], intervals=[.5])['summary']['intervals'][0]
        self.assertAlmostEqual(summary['coverage'], 1 / 3)
        self.assertAlmostEqual(summary['below_fraction'], 1 / 3)
        self.assertAlmostEqual(summary['above_fraction'], 1 / 3)
        self.assertEqual(summary['mean_width'], 1)
        self.assertEqual(summary['mean_interval_score'], 5)

    def test_pinball_asymmetric(self):
        rows = e.evaluate([case(3, [1, 1]), case(-1, [1, 1])], quantiles=[.25])['cases']
        self.assertEqual(rows[0]['quantiles'][0]['pinball_loss'], .5)
        self.assertEqual(rows[1]['quantiles'][0]['pinball_loss'], 1.5)

    def test_quantile_interpolation(self):
        row = e.evaluate([case(1, [0, 1, 4])], quantiles=[.25, .5, .75])['cases'][0]
        self.assertEqual([q['value'] for q in row['quantiles']], [.5, 1, 2.5])

    def test_rank_histogram_no_ties(self):
        report = e.evaluate([case(-1, [0, 1]), case(.5, [0, 1]), case(2, [0, 1])])
        self.assertEqual([r['count'] for r in report['rank_histogram']], [1, 1, 1])
        self.assertTrue(all(abs(r['frequency'] - 1 / 3) < 1e-15 for r in report['rank_histogram']))

    def test_tie_ranks_are_split_fractionally(self):
        report = e.evaluate([case(1, [0, 1, 1])])
        self.assertEqual([r['count'] for r in report['rank_histogram']], [0, 1 / 3, 1 / 3, 1 / 3])

    def test_rank_histogram_requires_equal_ensemble_sizes(self):
        self.assertIsNone(e.evaluate([case(1, [1]), case(1, [1, 2])])['rank_histogram'])

    def test_one_member_fair_score_undefined(self):
        report = e.evaluate([case(1, [2])])
        self.assertEqual(report['cases'][0]['crps'], 1)
        self.assertIsNone(report['cases'][0]['fair_crps'])
        self.assertIsNone(report['cases'][0]['sample_spread'])
        self.assertIsNone(report['summary']['mean_fair_crps'])

    def test_mixed_fair_score_is_not_silently_dropped(self):
        report = e.evaluate([case(1, [2]), case(1, [0, 2])])
        self.assertIsNone(report['summary']['mean_fair_crps'])
        self.assertEqual(report['summary']['mean_crps'], .75)

    def test_spread_skill_ratio(self):
        report = e.evaluate([case(0, [0, 2]), case(0, [-1, 1])])
        self.assertAlmostEqual(report['summary']['rmse'], 1 / math.sqrt(2))
        self.assertEqual(report['summary']['rms_population_spread'], 1)
        self.assertAlmostEqual(report['summary']['spread_skill_ratio'], math.sqrt(2))
        self.assertIsNone(e.evaluate([case(1, [0, 2])])['summary']['spread_skill_ratio'])

    def test_crps_against_independent_quadratic_reference(self):
        rng = random.Random(741)
        for _ in range(100):
            members = [rng.uniform(-10, 10) for _ in range(rng.randint(2, 12))]
            y = rng.uniform(-10, 10)
            n = len(members)
            first = sum(abs(x - y) for x in members) / n
            pair = sum(abs(x - z) for x in members for z in members)
            expected = first - pair / (2 * n * n)
            fair = first - pair / (2 * n * (n - 1))
            actual = e.evaluate([case(y, members)])['cases'][0]
            self.assertAlmostEqual(actual['crps'], expected, places=12)
            self.assertAlmostEqual(actual['fair_crps'], fair, places=12)

    def test_large_offset_and_exact_integer_members(self):
        y = 10**100 - 2
        row = e.evaluate([case(y, [10**100 - 4, 10**100])], quantiles=[.5])['cases'][0]
        self.assertEqual(row['error'], 0)
        self.assertEqual(row['population_spread'], 2)
        self.assertEqual(row['crps'], 1)
        self.assertEqual(row['fair_crps'], 0)

    def test_tiny_scores_not_silently_zero(self):
        report = e.evaluate([case(0, [5e-324])])
        self.assertEqual(report['cases'][0]['absolute_error'], 5e-324)
        self.assertIsNone(report['cases'][0]['squared_error'])
        self.assertEqual(report['summary']['rmse'], 5e-324)
        json.dumps(report, allow_nan=False)

    def test_inputs_are_unchanged(self):
        data = [case(2, [3, 1])]
        before = copy.deepcopy(data)
        self.assertEqual(e.evaluate(data), e.evaluate(data))
        self.assertEqual(data, before)

    def test_invalid_cases_are_rejected(self):
        bad = [[], [case(1, [])], [case(True, [1])], [case(1, [None])], [case(1, [float('nan')])],
               [case(1, [float('inf')])], [case(1, ['1'])], [case(1, [10**101])], [{'observed': 1, 'members': [1], 'extra': 0}]]
        for cases in bad:
            with self.subTest(cases=cases), self.assertRaises(ValueError): e.evaluate(cases)

    def test_invalid_levels_are_rejected(self):
        for levels in [[], [0], [1], [.5, .5], [.9, .5], [True], [float('nan')]]:
            with self.subTest(levels=levels), self.assertRaises(ValueError): e.evaluate([case(0, [0])], quantiles=levels)
            with self.assertRaises(ValueError): e.evaluate([case(0, [0])], intervals=levels)

    def test_resource_limits(self):
        with self.assertRaises(ValueError): e.evaluate([case(0, [0])] * 2001)
        with self.assertRaises(ValueError): e.evaluate([case(0, [0] * 501)])
        with self.assertRaises(ValueError): e.evaluate([case(0, [0] * 500)] * 201)

    def test_csv_rejects_formulas(self):
        report = e.evaluate([case(1, [2])])
        rows = list(csv.DictReader(io.StringIO(e.cases_csv(report))))
        self.assertEqual(rows[0]['case'], '0')
        self.assertEqual(rows[0]['fair_crps'], '')
        report['cases'][0]['mean'] = '=cmd'
        with self.assertRaises(ValueError): e.cases_csv(report)

    def test_scores_ignore_member_order(self):
        original = e.evaluate([case(3, [1, 5, 2, 4])])
        permuted = e.evaluate([case(3, [4, 2, 1, 5])])
        self.assertEqual(original, permuted)

    def test_translation_invariance(self):
        a = e.evaluate([case(3, [1, 5, 2, 4])])['cases'][0]
        b = e.evaluate([case(1003, [1001, 1005, 1002, 1004])])['cases'][0]
        for key in ['error', 'absolute_error', 'crps', 'fair_crps', 'population_spread', 'sample_spread']:
            self.assertEqual(a[key], b[key])

    def test_csv_rejects_unrepresentable_integer(self):
        report = e.evaluate([case(1, [2])])
        report['cases'][0]['mean'] = 10**400
        with self.assertRaises(ValueError): e.cases_csv(report)

    def test_observed_calibration_adapter(self):
        from tools.experiment import observed_calibration
        spec = {'width': 6, 'height': 6, 'seeds': [1, 2, 3],
                'candidates': [{'id': 7, 'density': 80, 'threshold': 30}],
                'observations': [{'tick': 0, 'metric': 'population', 'value': 28, 'weight': 3},
                                 {'tick': 1, 'metric': 'population', 'value': 28, 'weight': 1},
                                 {'tick': 1, 'metric': 'moves', 'value': 2, 'weight': 1}]}
        record = observed_calibration.evaluate(spec)
        result = e.evaluate_calibration(record, 7, 'population')
        self.assertEqual(result['summary']['cases'], 2)
        self.assertEqual(result['cases'][0]['member_count'], 3)
        with self.assertRaises(ValueError): e.evaluate_calibration(record, 8, 'population')
        with self.assertRaises(ValueError): e.evaluate_calibration(record, 7, 'unknown')
        changed = copy.deepcopy(record); changed['payload']['results'][0]['rows'][0]['value'] += 1
        with self.assertRaises(ValueError): e.evaluate_calibration(changed, 7, 'population')


if __name__ == '__main__': unittest.main()
