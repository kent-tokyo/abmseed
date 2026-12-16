import copy
import csv
import io
import json
import math
import unittest

from tools.experiment import spatial_fermi as f
from tools.experiment.digest import wrap


def game(w=3, h=3, **kwargs):
    return f.model(w, h, [[3, 0], [5, 1]], **kwargs)


class SpatialFermiTests(unittest.TestCase):
    def test_von_neumann_neighbors_fixed(self):
        cfg = game()
        self.assertEqual(f.neighbors(cfg, 0), [1, 3])
        self.assertEqual(f.neighbors(cfg, 4), [1, 3, 5, 7])

    def test_moore_neighbors_fixed(self):
        cfg = game(neighborhood='moore')
        self.assertEqual(f.neighbors(cfg, 0), [1, 3, 4])
        self.assertEqual(f.neighbors(cfg, 4), [0, 1, 2, 3, 5, 6, 7, 8])

    def test_periodic_wrap(self):
        cfg = game(periodic=True)
        self.assertEqual(f.neighbors(cfg, 0), [1, 2, 3, 6])
        cfg = game(neighborhood='moore', periodic=True)
        self.assertEqual(f.neighbors(cfg, 0), list(range(1, 9)))

    def test_small_torus_deduplicates_and_excludes_self(self):
        cfg = game(2, 2, periodic=True, neighborhood='moore')
        self.assertEqual(f.neighbors(cfg, 0), [1, 2, 3])
        self.assertEqual(f.neighbors(game(1, 1, periodic=True), 0), [])
        self.assertEqual(f.neighbors(game(1, 2, periodic=True), 0), [1])

    def test_payoff_sum_and_vacancies(self):
        cfg = game(2, 2)
        self.assertEqual(f.payoffs(cfg, [0, 1, -1, 0]), [0, 10, None, 0])

    def test_payoff_mean_excludes_vacancy(self):
        cfg = game(2, 2, payoff_mode='mean')
        self.assertEqual(f.payoffs(cfg, [0, 1, -1, 0]), [0, 5, None, 0])

    def test_isolate_has_zero_payoff(self):
        self.assertEqual(f.payoffs(game(2, 2), [0, -1, -1, 1]), [0, None, None, 0])

    def test_fermi_probability(self):
        self.assertEqual(f.imitation_probability(0, 0, 1), .5)
        self.assertAlmostEqual(f.imitation_probability(0, 1, 1), 1 / (1 + math.exp(-1)))
        self.assertAlmostEqual(f.imitation_probability(1, 0, 1), 1 / (1 + math.exp(1)))
        self.assertEqual(f.imitation_probability(-8e6, 8e6, 1e-6), 1)
        self.assertEqual(f.imitation_probability(8e6, -8e6, 1e-6), 0)

    def test_empty_lattice(self):
        state = f.create_checkpoint(game(2, 2), [-1] * 4, 1)
        result = f.advance(state, 2, events=True)
        self.assertEqual(f.inspect_checkpoint(result['checkpoint'])['board'], [-1] * 4)
        self.assertEqual(result['events'], [])
        self.assertIsNone(result['series'][0]['fraction_a'])
        self.assertIsNone(result['series'][0]['same_strategy_fraction'])

    def test_uniform_population_stays_uniform_without_mutation(self):
        for strategy in (0, 1):
            cfg = game(3, 2, update='synchronous')
            result = f.advance(f.create_checkpoint(cfg, [strategy] * 6, 100), 30)
            self.assertEqual(f.inspect_checkpoint(result['checkpoint'])['board'], [strategy] * 6)

    def test_always_mutate_isolated_sites(self):
        cfg = game(2, 2, mutation=1)
        result = f.advance(f.create_checkpoint(cfg, [0, -1, -1, 1], 4), 1, events=True)
        self.assertEqual(f.inspect_checkpoint(result['checkpoint'])['board'], [1, -1, -1, 0])
        self.assertTrue(all(event['mutated'] for event in result['events']))
        self.assertTrue(all(event['neighbor'] is None for event in result['events']))

    def test_mutation_never_changes_vacancy(self):
        cfg = game(3, 1, mutation=1)
        result = f.advance(f.create_checkpoint(cfg, [0, -1, 1], 4), 10)
        self.assertEqual(f.inspect_checkpoint(result['checkpoint'])['board'][1], -1)

    def test_summary_counts_and_edges(self):
        state = f.create_checkpoint(game(2, 2), [0, 0, 1, -1], 1)
        s = f.summary(state)
        self.assertEqual((s['strategy_a'], s['strategy_b'], s['vacant']), (2, 1, 1))
        self.assertEqual((s['occupied_edges'], s['same_strategy_edges']), (2, 1))
        self.assertEqual(s['same_strategy_fraction'], .5)
        self.assertAlmostEqual(s['fraction_a'], 2 / 3)
        self.assertEqual(s['mean_payoff_a'], 3)
        self.assertEqual(s['mean_payoff_b'], 5)

    def test_synchronous_reproducibility(self):
        checkpoint = f.create_checkpoint(game(3, 2), [0, 1, 0, 1, 0, 1], 8)
        self.assertEqual(f.advance(checkpoint, 30, events=True), f.advance(checkpoint, 30, events=True))

    def test_asynchronous_reproducibility(self):
        cfg = game(3, 2, update='asynchronous', mutation=.1)
        checkpoint = f.create_checkpoint(cfg, [0, 1, 0, 1, 0, 1], 8)
        self.assertEqual(f.advance(checkpoint, 20, events=True), f.advance(checkpoint, 20, events=True))

    def test_synchronous_events_use_starting_board(self):
        cfg = game(2, 2, mutation=1)
        board = [0, 1, 1, 0]
        result = f.advance(f.create_checkpoint(cfg, board, 4), 1, events=True)
        self.assertEqual([event['previous'] for event in result['events']], board)
        self.assertEqual([event['own_payoff'] for event in result['events']], f.payoffs(cfg, board))

    def test_asynchronous_updates_visit_each_occupied_site_once(self):
        cfg = game(3, 2, update='asynchronous')
        result = f.advance(f.create_checkpoint(cfg, [0, 1, -1, 1, 0, 1], 1), 2, events=True)
        for tick in (0, 1):
            self.assertEqual(sorted(e['site'] for e in result['events'] if e['tick'] == tick), [0, 1, 3, 4, 5])

    def test_fixed_seed_distinguishes_update_schedules(self):
        board = [0, 1, 0, 1, 0, 1]
        payoff = [[0, 0], [0, 0]]
        results = []
        for update in ('synchronous', 'asynchronous'):
            cfg = f.model(3, 2, payoff, update=update)
            checkpoint = f.create_checkpoint(cfg, board, 0)
            results.append(f.inspect_checkpoint(f.advance(checkpoint, 1)['checkpoint'])['board'])
        self.assertEqual(results, [[1, 1, 1, 0, 0, 0], [0, 1, 1, 0, 0, 0]])

    def test_isolated_no_mutation_is_stable(self):
        cfg = game(1, 1)
        checkpoint = f.create_checkpoint(cfg, [0], 1)
        result = f.advance(checkpoint, 3, events=True)
        self.assertEqual(f.inspect_checkpoint(result['checkpoint'])['board'], [0])
        self.assertTrue(all(not event['adopted'] and not event['mutated'] for event in result['events']))

    def test_checkpoint_resume_matches_whole_run(self):
        for update in ('synchronous', 'asynchronous'):
            cfg = game(3, 2, update=update, mutation=.04)
            initial = f.create_checkpoint(cfg, [0, 1, -1, 1, 0, 1], 99)
            whole = f.advance(initial, 12, events=True)
            part = f.advance(initial, 5, events=True)
            rest = f.advance(part['checkpoint'], 7, events=True)
            self.assertEqual(whole['checkpoint'], rest['checkpoint'])
            self.assertEqual(whole['series'], part['series'] + rest['series'][1:])
            self.assertEqual(whole['events'], part['events'] + rest['events'])

    def test_zero_steps_and_json_roundtrip(self):
        state = f.create_checkpoint(game(), [0] * 9, 2**64 - 1)
        result = f.advance(json.loads(json.dumps(state)), 0)
        self.assertEqual(result['checkpoint'], state)
        self.assertEqual(result['events'], None)
        self.assertEqual(f.inspect_checkpoint(state)['seed'], str(2**64 - 1))

    def test_fork_changes_model_and_seed(self):
        state = f.advance(f.create_checkpoint(game(2, 2), [0, 1, 1, 0], 10), 3)['checkpoint']
        branch = f.fork(state, game(2, 2, mutation=1), seed=11)
        old, new = f.inspect_checkpoint(state), f.inspect_checkpoint(branch)
        self.assertEqual(new['tick'], old['tick'])
        self.assertEqual(new['board'], old['board'])
        self.assertEqual(new['seed'], '11')
        with self.assertRaises(ValueError): f.fork(state, game(4, 1))

    def test_checkpoint_integrity(self):
        state = f.create_checkpoint(game(2, 2), [0, 1, 1, 0], 1)
        changed = copy.deepcopy(state); changed['payload']['board'][0] = 1
        with self.assertRaises(ValueError): f.inspect_checkpoint(changed)
        payload = f.inspect_checkpoint(state); payload['board'][0] = 2
        with self.assertRaises(ValueError): f.inspect_checkpoint(wrap(payload))

    def test_board_and_series_csv(self):
        state = f.create_checkpoint(game(2, 2), [0, 1, -1, 0], 1)
        rows = list(csv.DictReader(io.StringIO(f.board_csv(state))))
        self.assertEqual(rows[2], {'x': '0', 'y': '1', 'strategy': '-1'})
        series = f.advance(state, 1)['series']
        self.assertEqual(len(list(csv.DictReader(io.StringIO(f.series_csv(series))))), 2)
        series[0]['mean_payoff_a'] = '=cmd'
        with self.assertRaises(ValueError): f.series_csv(series)

    def test_limits_and_invalid_inputs(self):
        calls = [lambda: game(True, 2), lambda: game(1, 1, temperature=0), lambda: game(1, 1, mutation=2),
                 lambda: game(1, 1, periodic=1), lambda: game(1, 1, update='random'),
                 lambda: f.model(1, 1, [[1, float('nan')], [1, 2]]),
                 lambda: f.create_checkpoint(game(1, 1), [True], 0),
                 lambda: f.create_checkpoint(game(1, 1), [0], '01'),
                 lambda: f.advance(f.create_checkpoint(game(1, 1), [0], 0), 1001),
                 lambda: f.advance(f.create_checkpoint(game(100, 100), [0]*10000, 0), 11)]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_inputs_remain_unchanged(self):
        cfg = game(2, 2)
        board = [0, 1, 1, 0]
        original = copy.deepcopy((cfg, board))
        state = f.create_checkpoint(cfg, board, 9)
        f.advance(state, 10)
        self.assertEqual((cfg, board), original)


if __name__ == '__main__': unittest.main()
