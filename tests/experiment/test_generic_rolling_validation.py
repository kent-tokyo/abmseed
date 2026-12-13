import copy
import csv
import io
import json
import unittest

from tools.experiment import generic_rolling_validation as v
from tools.experiment.digest import wrap


def spec():
    return {'model': 'counter', 'revision': 'v1',
            'candidates': [{'id': 'slow', 'parameters': {'rate': 1}}, {'id': 'correct', 'parameters': {'rate': 2}}],
            'observations': [{'tick': i, 'metric': 'level', 'value': i * 2} for i in reversed(range(6))],
            'initial_train': 2, 'horizon': 2, 'step': 2,
            'train_seeds': [1, 2], 'validation_seeds': [3, 4]}


class Counter:
    def __init__(self, params, seed):
        self.rate = params['rate']
        self.seed = seed
        self.level = 0

    def step(self):
        self.level += self.rate

    def metrics(self):
        return {'level': self.level}


class RollingValidationTests(unittest.TestCase):
    def setUp(self):
        self.plan = v.create_plan(spec())
        self.record = v.run(self.plan, Counter)

    def test_windows_and_detached_plan_views(self):
        self.assertEqual(v.plan_folds(self.plan), [
            {'index': 0, 'train_ticks': [0, 1], 'validation_ticks': [2, 3]},
            {'index': 1, 'train_ticks': [0, 1, 2, 3], 'validation_ticks': [4, 5]}])
        self.assertEqual(v.plan_observations(self.plan)[0]['tick'], 0)
        view = v.plan_candidates(self.plan)
        view[0]['parameters']['rate'] = 99
        self.assertEqual(v.plan_candidates(self.plan)[0]['parameters']['rate'], 1)

    def test_selection_predictions_scores_and_csv(self):
        self.assertEqual([x['candidate'] for x in v.selections(self.record)], ['correct', 'correct'])
        self.assertEqual(v.training_scores(self.record, 0)[0]['score'], .5)
        self.assertEqual(v.training_predictions(self.record, 0, 'correct')[1]['prediction'], 2)
        self.assertEqual(v.validation_predictions(self.record)[0]['tick'], 2)
        self.assertEqual(v.overall_score(self.record)['score'], 0)
        self.assertEqual(v.metric_scores(self.record)[0]['metric'], 'level')
        self.assertEqual(v.validation_scores(self.record)[1]['score'], 0)
        self.assertEqual(v.compare_candidates(self.record, 'slow', 'correct')[0]['difference'], .5)
        self.assertEqual(len(v.largest_residuals(self.record, 2)), 2)
        self.assertEqual(v.missing_predictions(self.record), [])
        self.assertEqual(v.fold(self.record, 1)['index'], 1)
        self.assertEqual(len(v.folds(self.record)), 2)
        self.assertEqual(v.describe(self.record)['model'], 'counter')
        self.assertEqual(len(list(csv.DictReader(io.StringIO(v.training_csv(self.record, 0))))), 4)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(v.validation_csv(self.record))))), 4)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(v.fold_scores_csv(self.record))))), 2)

    def test_json_roundtrip_replay_and_large_seeds(self):
        s = spec()
        s['validation_seeds'] = [str(2**64 - 1)]
        seen = []
        def factory(params, seed):
            seen.append(seed)
            return Counter(params, seed)
        record = v.run(v.create_plan(s), factory)
        self.assertIn(2**64 - 1, seen)
        self.assertTrue(v.replay(json.loads(json.dumps(record)), factory))
        self.assertFalse(v.replay(record, lambda p, seed: Counter({'rate': 3}, seed)))

    def test_validation_missing_is_not_dropped(self):
        class Missing(Counter):
            def metrics(self):
                return {'level': None if self.seed == 3 else self.level}
        record = v.run(self.plan, Missing)
        self.assertIsNone(v.overall_score(record)['score'])
        self.assertEqual(v.overall_score(record)['missing'], 4)
        self.assertEqual(len(v.missing_predictions(record)), 4)
        self.assertIsNone(v.metric_scores(record)[0]['score'])
        self.assertEqual(v.largest_residuals(record), [])

    def test_incomplete_candidate_cannot_win(self):
        class Missing(Counter):
            def metrics(self):
                return {'level': None if self.rate == 2 and self.seed == 1 else self.level}
        record = v.run(self.plan, Missing)
        self.assertEqual(v.selections(record)[0]['candidate'], 'slow')
        self.assertIsNone(v.training_scores(record, 0)[1]['score'])

    def test_ties_follow_candidate_order(self):
        s = spec()
        s['candidates'][0]['parameters']['rate'] = 2
        self.assertEqual(v.selections(v.run(v.create_plan(s), Counter))[0]['candidate'], 'slow')

    def test_future_observations_do_not_change_prior_training(self):
        s = spec()
        s['observations'][0]['value'] = 999
        changed = v.run(v.create_plan(s), Counter)
        self.assertEqual(v.fold(changed, 0)['training'], v.fold(self.record, 0)['training'])
        self.assertEqual(v.fold(changed, 0)['selected'], v.fold(self.record, 0)['selected'])

    def test_tampered_selection_and_plan_are_rejected(self):
        payload = v.inspect_run(self.record)
        payload['folds'][0]['selected'] = 'slow'
        with self.assertRaises(ValueError): v.inspect_run(wrap(payload))
        payload = v.inspect_plan(self.plan)
        payload['folds'][0]['train_ticks'].append(2)
        with self.assertRaises(ValueError): v.inspect_plan(wrap(payload))
        bad = copy.deepcopy(self.record)
        bad['payload']['folds'][0]['selected'] = 'slow'
        with self.assertRaises(ValueError): v.inspect_run(bad)

    def test_reject_invalid_inputs(self):
        variants = []
        for key, value in [('train_seeds', [3]), ('train_seeds', [True]), ('train_seeds', ['01']), ('step', 1), ('initial_train', 20)]:
            s = spec(); s[key] = value; variants.append(s)
        s = spec(); s['observations'].append(copy.deepcopy(s['observations'][0])); variants.append(s)
        s = spec(); s['observations'][0]['value'] = float('nan'); variants.append(s)
        s = spec(); s['observations'][0]['weight'] = 0; variants.append(s)
        s = spec(); s['candidates'][0]['id'] = '=bad'; variants.append(s)
        for item in variants:
            with self.subTest(item=item), self.assertRaises(ValueError): v.create_plan(item)
        with self.assertRaises(ValueError): v.fold(self.record, True)
        with self.assertRaises(ValueError): v.training_predictions(self.record, 0, 'unknown')
        with self.assertRaises(ValueError): v.largest_residuals(self.record, 0)

    def test_resource_limit_precedes_model_construction(self):
        s = spec()
        s['observations'] = [{'tick': i * 100, 'metric': 'level', 'value': i} for i in range(100)]
        s['train_seeds'] = list(range(32))
        s['validation_seeds'] = [100]
        with self.assertRaises(ValueError): v.create_plan(s)

    def test_real_schelling_model(self):
        try:
            import abmseed
        except ImportError:
            self.skipTest('abmseed extension unavailable')
        class Town:
            def __init__(self, params, seed):
                self.model = abmseed.Schelling(8, 8, 80, params['threshold'], seed)
                self.stats = self.model.step(0)
            def step(self): self.stats = self.model.step(1)
            def metrics(self): return {'unhappy': self.stats['unhappy_count']}
        model = Town({'threshold': 30}, 10)
        obs = []
        for tick in range(5):
            obs.append({'tick': tick, 'metric': 'unhappy', 'value': model.metrics()['unhappy']})
            model.step()
        s = spec(); s.update(observations=obs, candidates=[{'id':'town', 'parameters':{'threshold':30}}], horizon=1, step=1)
        record = v.run(v.create_plan(s), Town)
        self.assertEqual(len(v.validation_predictions(record)), 3)
        self.assertTrue(v.replay(record, Town))


if __name__ == '__main__': unittest.main()
