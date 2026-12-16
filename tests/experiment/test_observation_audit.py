import copy
import csv
import io
import json
import unittest

from tools.experiment import observation_audit as a


def row(tick, metric='x', value=1, **extra):
    return {'tick': tick, 'metric': metric, 'value': value, **extra}


class ObservationAuditTests(unittest.TestCase):
    def test_twenty_one_distinct_diagnostics(self):
        cases = [
            ('empty_dataset', [], {}),
            ('invalid_record', [42], {}),
            ('invalid_tick', [row(True)], {}),
            ('invalid_metric', [row(0, '=evil')], {}),
            ('missing_value', [row(0, value=None)], {}),
            ('invalid_value', [row(0, value=float('nan'))], {}),
            ('invalid_weight', [row(0, weight=0)], {}),
            ('duplicate_observation', [row(0), row(0)], {}),
            ('out_of_order', [row(2), row(1)], {}),
            ('missing_expected_metric', [row(0)], {'expected_metrics': ['x', 'y']}),
            ('unexpected_metric', [row(0, 'y')], {'expected_metrics': ['x']}),
            ('insufficient_observations', [row(0)], {'min_count': 2}),
            ('constant_series', [row(0), row(1)], {}),
            ('below_minimum', [row(0, value=-1)], {'bounds': {'x': [0, 2]}}),
            ('above_maximum', [row(0, value=3)], {'bounds': {'x': [0, 2]}}),
            ('negative_value', [row(0, value=-1)], {'nonnegative_metrics': ['x']}),
            ('irregular_interval', [row(0), row(1), row(3)], {}),
            ('missing_interval', [row(0), row(3)], {'expected_interval': 1}),
            ('excessive_change', [row(0, value=1), row(1, value=4)], {'max_change': {'x': 2}}),
            ('robust_outlier', [row(0), row(1), row(2, value=100)], {'outlier_threshold': 3}),
            ('missing_shared_tick', [row(0), row(1), row(0, 'y')], {'shared_timeline': True}),
        ]
        self.assertEqual(len(cases), 21)
        for code, records, policy in cases:
            with self.subTest(code=code):
                report = a.audit(records, policy)
                self.assertGreater(report['counts'][code], 0)
                self.assertEqual(report['counts'][code], sum(i['code'] == code for i in report['issues']))
                self.assertEqual(report['errors'] + report['warnings'], len(report['issues']))
                json.dumps(report, allow_nan=False)

    def test_valid_data_and_weighted_observations(self):
        rows = [row(0, value=1, weight=.5), row(1, value=2, weight=2), row(2, value=3, weight=1)]
        report = a.audit(rows, {'expected_metrics': ['x'], 'min_count': 3, 'expected_interval': 1,
                                'bounds': {'x': [0, 5]}, 'nonnegative_metrics': ['x'],
                                'max_change': {'x': 2}, 'outlier_threshold': 3, 'shared_timeline': True})
        self.assertEqual(report['issues'], [])
        self.assertEqual(report['metrics'], ['x'])

    def test_duplicate_does_not_influence_series_statistics(self):
        report = a.audit([row(0, value=0), row(0, value=100), row(1, value=0)])
        self.assertEqual(report['counts']['duplicate_observation'], 1)
        self.assertEqual(report['counts']['constant_series'], 1)

    def test_valid_duplicate_after_missing_supplies_first_finite_value(self):
        report = a.audit([row(0, value=None), row(0, value=1), row(1, value=1)])
        self.assertEqual(report['counts']['missing_value'], 1)
        self.assertEqual(report['counts']['duplicate_observation'], 1)
        self.assertEqual(report['counts']['constant_series'], 1)
        self.assertEqual(report['counts']['insufficient_observations'], 0)

    def test_missing_values_are_excluded_and_reported(self):
        report = a.audit([row(0, value=1), row(1, value=None), row(2, value=3)], {'expected_interval': 1})
        self.assertEqual(report['counts']['missing_value'], 1)
        self.assertEqual(report['counts']['missing_interval'], 1)
        self.assertEqual(next(x for x in report['issues'] if x['code'] == 'missing_interval')['detail']['missing_grid_points'], 1)

    def test_nonfinite_large_and_boolean_values_are_invalid(self):
        for value in [True, float('inf'), float('-inf'), float('nan'), 10**400, 2**53 + 1, '2']:
            with self.subTest(value=value):
                self.assertEqual(a.audit([row(0, value=value)])['counts']['invalid_value'], 1)
        self.assertEqual(a.audit([row(0, value=2**53)])['counts']['invalid_value'], 0)

    def test_zero_mad_and_positive_mad(self):
        report = a.audit([row(0, value=1), row(1, value=2), row(2, value=3), row(3, value=100)], {'outlier_threshold': 5})
        outliers = [x['tick'] for x in report['issues'] if x['code'] == 'robust_outlier']
        self.assertEqual(outliers, [3])
        report = a.audit([row(0), row(1), row(2, value=2)], {'outlier_threshold': 5})
        self.assertEqual(report['counts']['robust_outlier'], 1)

    def test_shared_timeline_is_bounded_and_summarized(self):
        rows = [row(i) for i in range(30)] + [row(0, 'y')]
        report = a.audit(rows, {'shared_timeline': True})
        issue = next(i for i in report['issues'] if i['code'] == 'missing_shared_tick')
        self.assertEqual(issue['detail']['count'], 29)
        self.assertEqual(issue['detail']['first_ticks'], list(range(1, 11)))

    def test_invalid_policies_rejected(self):
        policies = [{'typo': 2}, {'expected_metrics': ['x', 'x']}, {'expected_metrics': ['=x']},
                    {'min_count': True}, {'expected_interval': 0}, {'shared_timeline': 1},
                    {'bounds': {'x': [4, 1]}}, {'bounds': {'x': [float('nan'), 1]}},
                    {'max_change': {'x': -1}}, {'outlier_threshold': float('inf')}]
        for policy in policies:
            with self.subTest(policy=policy), self.assertRaises(ValueError): a.audit([], policy)

    def test_resource_limits(self):
        with self.assertRaises(ValueError): a.audit([row(0)] * 10001)
        with self.assertRaises(ValueError): a.audit([row(0, 'm' + str(i)) for i in range(101)])

    def test_no_mutation_and_determinism(self):
        rows = [row(0, value=1), row(2, value=4)]
        policy = {'bounds': {'x': [0, 3]}, 'expected_interval': 1}
        initial = copy.deepcopy((rows, policy))
        one, two = a.audit(rows, policy), a.audit(rows, policy)
        self.assertEqual(one, two)
        one['policy']['bounds']['x'][0] = -10
        self.assertEqual((rows, policy), initial)
        self.assertEqual(two['policy']['bounds']['x'][0], 0)

    def test_csv_is_safe_and_roundtrips(self):
        report = a.audit([row(0, value=None)])
        items = list(csv.DictReader(io.StringIO(a.issues_csv(report))))
        self.assertEqual(items[0]['code'], 'missing_value')
        self.assertEqual(items[0]['metric'], 'x')
        report['issues'][0]['metric'] = '=cmd'
        with self.assertRaises(ValueError): a.issues_csv(report)
        report['issues'][0]['metric'] = 'x'
        report['issues'][0]['row'] = '=cmd'
        with self.assertRaises(ValueError): a.issues_csv(report)

    def test_observed_calibration_csv_interoperability(self):
        from tools.experiment.observed_calibration import read_observations
        source = io.StringIO('tick,metric,value,weight\n0,population,80,1\n1,population,79,1\n')
        observations = read_observations(source)
        report = a.audit(observations, {'expected_metrics': ['population'], 'expected_interval': 1, 'nonnegative_metrics': ['population']})
        self.assertEqual(report['issues'], [])

    def test_boundary_rules_are_strict(self):
        report = a.audit([row(0, value=0), row(1, value=2)], {'bounds': {'x': [0, 2]}, 'max_change': {'x': 2}})
        self.assertEqual(report['counts']['below_minimum'], 0)
        self.assertEqual(report['counts']['above_maximum'], 0)
        self.assertEqual(report['counts']['excessive_change'], 0)


if __name__ == '__main__': unittest.main()
