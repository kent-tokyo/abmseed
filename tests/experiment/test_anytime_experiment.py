import copy
import csv
import io
import json
import math
import unittest

from tools.experiment import anytime_experiment as a
from tools.experiment.digest import wrap


def spec(**changes):
    result = {'model': 'demo', 'parameters_a': {'offset': 0}, 'parameters_b': None,
              'seeds': list(range(1, 101)), 'lower': 0, 'upper': 1, 'alpha': .05,
              'min_samples': 10, 'batch_size': 10, 'stop_rule': 'budget', 'target_half_width': None}
    result.update(changes)
    return result


def simulate(params, seed):
    return min(1, (seed % 7) / 10 + params['offset'])


def all_steps(checkpoint, fn=simulate):
    return a.advance(checkpoint, fn, 1000)


class AnytimeExperimentTests(unittest.TestCase):
    def test_seed_normalization_and_schedule(self):
        plan = a.create_plan(spec(seeds=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], min_samples=4, batch_size=3))
        self.assertEqual(a.planned_looks(plan), [4, 7, 10, 11])
        self.assertEqual(a.inspect_plan(plan)['spec']['seeds'][0], '1')

    def test_single_sample_mean_and_hoeffding_interval(self):
        plan = a.create_plan(spec(seeds=list(range(100)), min_samples=100, batch_size=1))
        result = a.report(all_steps(a.create_checkpoint(plan), lambda p, seed: .5))
        look = result['looks'][0]
        expected = math.sqrt(math.log(80) / 200)
        self.assertAlmostEqual(look['mean'], .5)
        self.assertAlmostEqual(look['lower'], .5 - expected)
        self.assertAlmostEqual(look['upper'], .5 + expected)
        self.assertEqual(result['status'], 'budget')

    def test_alpha_spending_second_look(self):
        plan = a.create_plan(spec(seeds=list(range(40)), min_samples=20, batch_size=20))
        report = a.report(all_steps(a.create_checkpoint(plan), lambda p, seed: .5))
        expected = math.sqrt(math.log(240) / 80)
        self.assertAlmostEqual(report['looks'][1]['half_width'], expected)

    def test_bounds_clamp_confidence_interval(self):
        result = a.report(all_steps(a.create_checkpoint(a.create_plan(spec())), lambda p, seed: 0))
        self.assertEqual(result['looks'][0]['lower'], 0)
        self.assertLessEqual(result['looks'][0]['upper'], 1)

    def test_paired_difference_and_shared_seeds(self):
        seen = []
        def fn(params, seed):
            seen.append((params['offset'], seed))
            return params['offset']
        plan = a.create_plan(spec(parameters_b={'offset': 1}, stop_rule='exclude_zero'))
        record = all_steps(a.create_checkpoint(plan), fn)
        result = a.report(record)
        self.assertTrue(result['paired'])
        self.assertEqual(result['status'], 'exclude_zero')
        self.assertEqual(result['samples'], 10)
        self.assertEqual(result['looks'][0]['mean'], 1)
        self.assertGreater(result['looks'][0]['lower'], 0)
        self.assertEqual(seen[:4], [(0, 1), (1, 1), (0, 2), (1, 2)])

    def test_precision_stops_at_scheduled_look(self):
        plan = a.create_plan(spec(stop_rule='precision', target_half_width=.4))
        result = a.report(all_steps(a.create_checkpoint(plan), lambda p, seed: .5))
        self.assertEqual(result['status'], 'precision')
        self.assertEqual(result['samples'], 20)
        self.assertGreater(result['looks'][0]['half_width'], .4)
        self.assertLessEqual(result['looks'][1]['half_width'], .4)

    def test_either_rule_prefers_precision(self):
        plan = a.create_plan(spec(parameters_b={'offset': 1}, stop_rule='either', target_half_width=1))
        report = a.report(all_steps(a.create_checkpoint(plan), lambda p, seed: p['offset']))
        self.assertEqual(report['status'], 'precision')

    def test_partial_advance_and_next_look(self):
        initial = a.create_checkpoint(a.create_plan(spec()))
        part = a.advance(initial, simulate, 13)
        result = a.report(part)
        self.assertEqual((result['status'], result['samples'], result['next_look']), ('running', 13, 20))
        self.assertEqual(len(result['looks']), 1)
        self.assertEqual(a.report(initial)['samples'], 0)

    def test_resume_matches_whole(self):
        initial = a.create_checkpoint(a.create_plan(spec()))
        one = all_steps(initial)
        part = a.advance(initial, simulate, 13)
        self.assertEqual(one, all_steps(part))

    def test_stopped_checkpoint_is_idempotent(self):
        plan = a.create_plan(spec(stop_rule='precision', target_half_width=.6))
        stopped = all_steps(a.create_checkpoint(plan), lambda p, seed: .5)
        def fail(*args): raise AssertionError('must not be called')
        self.assertEqual(a.advance(stopped, fail, 100), stopped)

    def test_zero_advance(self):
        checkpoint = a.create_checkpoint(a.create_plan(spec()))
        self.assertEqual(a.advance(checkpoint, simulate, 0), checkpoint)

    def test_json_roundtrip_and_maximum_u64_seed(self):
        plan = a.create_plan(spec(seeds=[str(2**64 - 1)], min_samples=1, batch_size=1))
        record = all_steps(a.create_checkpoint(plan))
        self.assertEqual(a.inspect_checkpoint(record)['samples'][0]['seed'], str(2**64 - 1))
        self.assertEqual(a.report(json.loads(json.dumps(record))), a.report(record))

    def test_replay(self):
        record = a.advance(a.create_checkpoint(a.create_plan(spec())), simulate, 15)
        self.assertTrue(a.replay(record, simulate))
        self.assertFalse(a.replay(record, lambda p, seed: 0))

    def test_model_parameters_are_detached(self):
        params = {'offset': 0, 'nested': [1]}
        plan = a.create_plan(spec(parameters_a=params))
        def mutate(p, seed):
            p['nested'].append(seed)
            return 0
        a.advance(a.create_checkpoint(plan), mutate, 5)
        self.assertEqual(params['nested'], [1])
        self.assertEqual(a.inspect_plan(plan)['spec']['parameters_a']['nested'], [1])

    def test_invalid_simulation_does_not_change_checkpoint(self):
        checkpoint = a.create_checkpoint(a.create_plan(spec()))
        with self.assertRaises(ValueError): a.advance(checkpoint, lambda p, seed: float('nan'), 1)
        with self.assertRaises(ValueError): a.advance(checkpoint, lambda p, seed: 2, 1)
        self.assertEqual(a.report(checkpoint)['samples'], 0)

    def test_digest_and_validated_samples(self):
        checkpoint = a.advance(a.create_checkpoint(a.create_plan(spec())), simulate, 1)
        bad = copy.deepcopy(checkpoint); bad['payload']['samples'][0]['a'] = 1.0
        with self.assertRaises(ValueError): a.inspect_checkpoint(bad)
        bad = a.inspect_checkpoint(checkpoint); bad['samples'][0]['seed'] = '2'
        with self.assertRaises(ValueError): a.inspect_checkpoint(wrap(bad))
        bad = a.inspect_checkpoint(checkpoint); bad['samples'][0]['a'] = float('nan')
        with self.assertRaises(ValueError): wrap(bad)

    def test_samples_cannot_continue_after_stop(self):
        plan = a.create_plan(spec(stop_rule='precision', target_half_width=.6))
        stopped = all_steps(a.create_checkpoint(plan), lambda p, seed: .5)
        payload = a.inspect_checkpoint(stopped)
        payload['samples'].append({'seed': '11', 'a': .5, 'b': None})
        with self.assertRaises(ValueError): a.inspect_checkpoint(wrap(payload))

    def test_csv_exports(self):
        checkpoint = a.advance(a.create_checkpoint(a.create_plan(spec())), simulate, 12)
        samples = list(csv.DictReader(io.StringIO(a.samples_csv(checkpoint))))
        looks = list(csv.DictReader(io.StringIO(a.looks_csv(checkpoint))))
        self.assertEqual(len(samples), 12)
        self.assertEqual(samples[0]['seed'], '1')
        self.assertEqual(samples[0]['b'], '')
        self.assertEqual(len(looks), 1)
        self.assertEqual(looks[0]['samples'], '10')

    def test_duplicate_seeds_and_invalid_options(self):
        variants = [spec(seeds=[1, '1'], min_samples=1, batch_size=1), spec(alpha=0), spec(alpha=1),
                    spec(lower=1, upper=1), spec(min_samples=0), spec(batch_size=0),
                    spec(stop_rule='exclude_zero'), spec(stop_rule='precision', target_half_width=0),
                    spec(stop_rule='budget', target_half_width=.1), spec(model='=cmd'),
                    spec(seeds=['01'], min_samples=1, batch_size=1)]
        for variant in variants:
            with self.subTest(variant=variant), self.assertRaises(ValueError): a.create_plan(variant)

    def test_limits(self):
        with self.assertRaises(ValueError): a.create_plan(spec(seeds=list(range(5001))))
        with self.assertRaises(ValueError): a.create_plan(spec(seeds=list(range(1001)), min_samples=1, batch_size=1))
        with self.assertRaises(ValueError): a.advance(a.create_checkpoint(a.create_plan(spec())), simulate, 1001)

    def test_tiny_alpha_does_not_underflow(self):
        plan = a.create_plan(spec(alpha=5e-324))
        result = a.report(all_steps(a.create_checkpoint(plan)))
        self.assertTrue(all(math.isfinite(row['lower']) and math.isfinite(row['upper']) for row in result['looks']))

    def test_paired_intervals_use_difference_range(self):
        single = a.create_plan(spec(seeds=list(range(100)), min_samples=100, batch_size=1))
        paired = a.create_plan(spec(parameters_b={'offset': 0}, seeds=list(range(100)), min_samples=100, batch_size=1))
        one = a.report(all_steps(a.create_checkpoint(single), lambda p, seed: .5))['looks'][0]
        two = a.report(all_steps(a.create_checkpoint(paired), lambda p, seed: .5))['looks'][0]
        self.assertAlmostEqual(two['half_width'], 2 * one['half_width'])

    def test_negative_pair_difference(self):
        plan = a.create_plan(spec(parameters_a={'offset': 1}, parameters_b={'offset': 0}, stop_rule='exclude_zero'))
        result = a.report(all_steps(a.create_checkpoint(plan), lambda p, seed: p['offset']))
        self.assertLess(result['looks'][0]['upper'], 0)
        self.assertEqual(result['looks'][0]['mean'], -1)


if __name__ == '__main__': unittest.main()
