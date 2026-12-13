import copy
import csv
import io
import json
import math
import unittest

from tools.experiment import well_mixed_moran as m
from tools.experiment.digest import wrap


def neutral(n=10, mutation=0):
    return m.model(n, [[3, 0], [5, 1]], intensity=0, mutation=mutation)


class MoranTests(unittest.TestCase):
    def test_payoffs_exclude_self(self):
        cfg = m.model(4, [[3, 0], [5, 1]])
        result = m.payoffs(cfg, 2)
        self.assertEqual(result['A'], 1)
        self.assertEqual(result['B'], 11 / 3)

    def test_boundary_payoffs_are_explicit(self):
        cfg = neutral()
        self.assertIsNone(m.payoffs(cfg, 0)['A'])
        self.assertIsNone(m.payoffs(cfg, 10)['B'])

    def test_neutral_transition(self):
        t = m.transition(neutral(), 3)
        self.assertAlmostEqual(t['increase'], .21)
        self.assertAlmostEqual(t['decrease'], .21)
        self.assertAlmostEqual(t['unchanged'], .58)

    def test_fitness_selection_changes_births(self):
        cfg = m.model(2, [[0, 2], [0, 0]], intensity=1)
        t = m.transition(cfg, 1)
        self.assertAlmostEqual(t['increase'], .5 / (1 + math.exp(-2)))
        self.assertAlmostEqual(t['decrease'], .5 / (1 + math.exp(2)))

    def test_extreme_selection_is_finite(self):
        cfg = m.model(5, [[1e6, 1e6], [-1e6, -1e6]], intensity=100)
        for k in range(6):
            t = m.transition(cfg, k)
            self.assertTrue(all(math.isfinite(x) and 0 <= x <= 1 for x in t.values()))
            self.assertAlmostEqual(sum(t.values()), 1)
        self.assertEqual(m.fixation_probability(cfg, 1), 1)

    def test_boundaries_absorb_without_mutation(self):
        cfg = neutral()
        self.assertEqual(m.transition(cfg, 0)['unchanged'], 1)
        self.assertEqual(m.transition(cfg, 10)['unchanged'], 1)
        self.assertEqual(m.fixation_probability(cfg, 0), 0)
        self.assertEqual(m.fixation_probability(cfg, 10), 1)

    def test_mutation_escapes_boundaries(self):
        cfg = neutral(mutation=.2)
        self.assertEqual(m.transition(cfg, 0)['increase'], .2)
        self.assertEqual(m.transition(cfg, 10)['decrease'], .2)
        with self.assertRaises(ValueError): m.fixation_probability(cfg, 1)

    def test_neutral_fixation_probability(self):
        cfg = neutral()
        for k in range(11):
            self.assertAlmostEqual(m.fixation_probability(cfg, k), k / 10)

    def test_selected_fixation_probability(self):
        cfg = m.model(2, [[0, 2], [0, 0]])
        self.assertAlmostEqual(m.fixation_probability(cfg, 1), 1 / (1 + math.exp(-2)))

    def test_stationary_binomial_at_half_mutation(self):
        distribution = m.stationary_distribution(neutral(n=6, mutation=.5))
        for k, value in enumerate(distribution):
            self.assertAlmostEqual(value, math.comb(6, k) / 64)
        self.assertAlmostEqual(sum(distribution), 1)

    def test_stationary_satisfies_detailed_balance(self):
        cfg = m.model(7, [[3, 0], [5, 1]], intensity=.8, mutation=.05)
        distribution = m.stationary_distribution(cfg)
        for k in range(7):
            self.assertAlmostEqual(distribution[k] * m.transition(cfg, k)['increase'], distribution[k + 1] * m.transition(cfg, k + 1)['decrease'])
        with self.assertRaises(ValueError): m.stationary_distribution(neutral())

    def test_checkpoint_resume_matches_whole_trajectory(self):
        initial = m.create_checkpoint(neutral(mutation=.01), 4, 123)
        full = m.advance(initial, 100)
        first = m.advance(initial, 40)
        second = m.advance(first['checkpoint'], 60)
        self.assertEqual(full['checkpoint'], second['checkpoint'])
        self.assertEqual(full['trajectory'], first['trajectory'] + second['trajectory'][1:])

    def test_zero_steps(self):
        initial = m.create_checkpoint(neutral(), 4, 7)
        result = m.advance(initial, 0)
        self.assertEqual(result['checkpoint'], initial)
        self.assertEqual(result['trajectory'], [{'tick': 0, 'count': 4}])

    def test_seed_u64_and_json_roundtrip(self):
        initial = m.create_checkpoint(neutral(), 4, 2**64 - 1)
        self.assertEqual(m.inspect_checkpoint(initial)['seed'], str(2**64 - 1))
        self.assertEqual(m.advance(json.loads(json.dumps(initial)), 3), m.advance(initial, 3))

    def test_seeded_draws_are_reproducible(self):
        left = m.advance(m.create_checkpoint(neutral(), 5, 22), 50)
        self.assertEqual(left, m.advance(m.create_checkpoint(neutral(), 5, '22'), 50))
        self.assertNotEqual(left['trajectory'], m.advance(m.create_checkpoint(neutral(), 5, 23), 50)['trajectory'])

    def test_fixed_seed_golden_trajectory(self):
        cfg = neutral(n=5, mutation=.1)
        trajectory = m.advance(m.create_checkpoint(cfg, 2, 42), 12)['trajectory']
        self.assertEqual([row['count'] for row in trajectory], [2, 2, 2, 3, 3, 4, 3, 2, 1, 1, 1, 2, 2])

    def test_fixation_matches_transition_ratio_formula(self):
        cfg = m.model(5, [[3, 0], [5, 1]], intensity=.2)
        products = [1.0]
        for k in range(1, 5):
            probabilities = m.transition(cfg, k)
            products.append(products[-1] * probabilities['decrease'] / probabilities['increase'])
        for k in range(1, 5):
            self.assertAlmostEqual(m.fixation_probability(cfg, k), sum(products[:k]) / sum(products))

    def test_fork_preserves_tick_and_population(self):
        first = m.advance(m.create_checkpoint(neutral(), 5, 3), 12)
        branch = m.fork(first['checkpoint'], neutral(mutation=.1))
        data = m.inspect_checkpoint(branch)
        self.assertEqual(data['tick'], 12)
        self.assertEqual(data['origin_tick'], 12)
        self.assertEqual(data['initial_count'], data['count'])
        self.assertEqual(m.inspect_checkpoint(m.fork(branch, neutral(), seed=99))['seed'], '99')
        with self.assertRaises(ValueError): m.fork(branch, neutral(n=9))

    def test_checkpoint_digest_and_structure(self):
        checkpoint = m.create_checkpoint(neutral(), 5, 1)
        modified = copy.deepcopy(checkpoint)
        modified['payload']['count'] = 6
        with self.assertRaises(ValueError): m.inspect_checkpoint(modified)
        payload = m.inspect_checkpoint(checkpoint)
        payload['count'] = 6
        with self.assertRaises(ValueError): m.inspect_checkpoint(wrap(payload))

    def test_ensemble_and_budget(self):
        result = m.ensemble(neutral(), 4, [1, 2, 3], 10)
        self.assertEqual(len(result['results']), 3)
        self.assertEqual(result['mean_count'], sum(x['count'] for x in result['results']) / 3)
        self.assertEqual(result, m.ensemble(neutral(), 4, [1, 2, 3], 10))
        with self.assertRaises(ValueError): m.ensemble(neutral(), 4, [1, '1'], 10)
        with self.assertRaises(ValueError): m.ensemble(neutral(), 4, list(range(6)), 100000)

    def test_trajectory_csv_roundtrip_and_injection(self):
        trajectory = m.advance(m.create_checkpoint(neutral(), 4, 3), 10)['trajectory']
        rows = list(csv.DictReader(io.StringIO(m.trajectory_csv(trajectory))))
        self.assertEqual(len(rows), 11)
        with self.assertRaises(ValueError): m.trajectory_csv([{'tick': '=cmd', 'count': 0}])
        with self.assertRaises(ValueError): m.trajectory_csv([{'tick': 0, 'count': 0}, {'tick': 1, 'count': 2}])

    def test_invalid_models_and_limits(self):
        invalid = [lambda: m.model(True, [[1, 2], [3, 4]]), lambda: m.model(2, [[1, 2]]),
                   lambda: m.model(2, [[1, float('nan')], [3, 4]]), lambda: m.model(2, [[1, 2], [3, 4]], intensity=-1),
                   lambda: m.model(2, [[1, 2], [3, 4]], mutation=.6), lambda: m.create_checkpoint(neutral(), 11, 1),
                   lambda: m.create_checkpoint(neutral(), 1, '01'), lambda: m.advance(m.create_checkpoint(neutral(), 1, 0), 100001)]
        for call in invalid:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_seeded_trajectory_stays_in_population(self):
        cfg = m.model(8, [[3, 0], [5, 1]], intensity=1.7, mutation=.1)
        for item in m.advance(m.create_checkpoint(cfg, 4, 789), 100)['trajectory']:
            self.assertGreaterEqual(item['count'], 0)
            self.assertLessEqual(item['count'], 8)

    def test_no_mutation_fixation_is_absorbing(self):
        cfg = neutral()
        for count in [0, cfg['population']]:
            trace = m.advance(m.create_checkpoint(cfg, count, 42), 40)['trajectory']
            self.assertTrue(all(row['count'] == count for row in trace))


if __name__ == '__main__': unittest.main()
