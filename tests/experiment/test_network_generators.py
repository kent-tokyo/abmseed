import copy
import itertools
import json
import subprocess
import sys
import unittest

from tools.experiment import network_generators as g
from tools.experiment import network_snapshot as ns
from tools.experiment import network_sir as sir
from tools.experiment.digest import wrap


class NetworkGenerators(unittest.TestCase):
    def test_all_topologies_and_expected_sizes(self):
        cases = [
            ('empty', {'n': 5}, 5, 0), ('path', {'n': 5}, 5, 4), ('cycle', {'n': 5}, 5, 5),
            ('complete', {'n': 5}, 5, 10), ('star', {'leaves': 4}, 5, 4), ('wheel', {'n': 6}, 6, 10),
            ('complete_bipartite', {'left': 2, 'right': 3}, 5, 6),
            ('complete_multipartite', {'sizes': [1, 2, 3]}, 6, 11),
            ('grid', {'rows': 3, 'columns': 4}, 12, 17),
            ('toroidal_grid', {'rows': 3, 'columns': 4}, 12, 24),
            ('ladder', {'rungs': 4}, 8, 10), ('circular_ladder', {'rungs': 4}, 8, 12),
            ('balanced_tree', {'branching': 3, 'height': 2}, 13, 12),
            ('binary_tree', {'height': 3}, 15, 14), ('ring_lattice', {'n': 7, 'degree': 4}, 7, 14),
            ('hypercube', {'dimension': 4}, 16, 32), ('barbell', {'clique_size': 3, 'bridge_nodes': 2}, 8, 9),
            ('lollipop', {'clique_size': 4, 'tail_nodes': 3}, 7, 9),
            ('windmill', {'cliques': 4, 'clique_size': 4}, 13, 24),
            ('friendship', {'triangles': 4}, 9, 12),
            ('erdos_renyi', {'n': 5, 'probability': 1, 'seed': 3}, 5, 10),
            ('fixed_edges', {'n': 8, 'edges': 7, 'seed': 4}, 8, 7),
            ('small_world', {'n': 8, 'degree': 4, 'probability': .8, 'seed': 9}, 8, 16),
        ]
        self.assertEqual(set(name for name, *_ in cases), set(g._NAMES))
        for name, arguments, nodes, edges in cases:
            with self.subTest(name=name):
                snapshot = g.generate(name, arguments)
                value = ns.inspect(snapshot)
                self.assertEqual(value['slots'], nodes)
                self.assertEqual(len(value['edges']), edges)
                self.assertFalse(value['directed'])
                self.assertEqual(value['removed'], [])
                self.assertEqual(len(set(map(tuple, value['edges']))), edges)
                self.assertTrue(all(a < b for a, b in value['edges']))

    def test_structural_invariants(self):
        self.assertEqual([x['degree'] for x in ns.degrees(g.ring_lattice(9, 4))], [4]*9)
        self.assertEqual([x['degree'] for x in ns.degrees(g.hypercube(5))], [5]*32)
        self.assertEqual([x['degree'] for x in ns.degrees(g.toroidal_grid(3, 3))], [4]*9)
        self.assertEqual(len(ns.components(g.barbell(4, 2))), 1)
        self.assertEqual(ns.inspect(g.binary_tree(4)), ns.inspect(g.balanced_tree(2, 4)))
        self.assertEqual(ns.inspect(g.friendship(3)), ns.inspect(g.windmill(3, 3)))
        self.assertEqual(ns.inspect(g.small_world(12, 4, 0, 22)), ns.inspect(g.ring_lattice(12, 4)))
        self.assertEqual(ns.inspect(g.erdos_renyi(10, 0, 1)), ns.inspect(g.empty(10)))
        self.assertEqual(ns.inspect(g.erdos_renyi(10, 1, 1)), ns.inspect(g.complete(10)))
        self.assertEqual(ns.inspect(g.fixed_edges(10, 45, 7)), ns.inspect(g.complete(10)))
        self.assertEqual(ns.inspect(g.hypercube(0)), ns.inspect(g.empty(1)))
        self.assertEqual(len(ns.inspect(g.path(0))['edges']), 0)

    def test_minimal_paths_cycles_and_clique_joins(self):
        def edges(snapshot):
            return ns.inspect(snapshot)['edges']
        self.assertEqual(edges(g.path(0)), [])
        self.assertEqual(edges(g.path(1)), [])
        self.assertEqual(edges(g.cycle(3)), [[0, 1], [0, 2], [1, 2]])
        self.assertEqual(edges(g.complete(0)), [])
        self.assertEqual(edges(g.ladder(1)), [[0, 1]])
        self.assertEqual(edges(g.barbell(2, 0)), [[0, 1], [1, 2], [2, 3]])
        self.assertEqual(edges(g.lollipop(3, 0)), [[0, 1], [0, 2], [1, 2]])
        self.assertEqual(edges(g.windmill(2, 2)), [[0, 1], [0, 2]])
        self.assertEqual(len(edges(g.circular_ladder(3))), 9)

    def test_random_reproducibility_and_distribution(self):
        for name, args in [('erdos_renyi', {'n': 30, 'probability': .2}),
                           ('fixed_edges', {'n': 30, 'edges': 50}),
                           ('small_world', {'n': 30, 'degree': 4, 'probability': .5})]:
            first = g.generate(name, {**args, 'seed': 1})
            self.assertEqual(first, g.generate(name, {**args, 'seed': 1}))
            self.assertNotEqual(first, g.generate(name, {**args, 'seed': 2}))
        # Every possible one-edge graph is reachable for this small case.
        observed = {tuple(ns.inspect(g.fixed_edges(4, 1, seed))['edges'][0]) for seed in range(100)}
        self.assertEqual(observed, set(itertools.combinations(range(4), 2)))

    def test_bounds_and_bad_arguments(self):
        requests = [('empty', {'n': True}), ('path', {'n': -1}), ('cycle', {'n': 2}),
                    ('complete', {'n': 1000}), ('star', {'leaves': 10000}),
                    ('wheel', {'n': 3}), ('complete_bipartite', {'left': 1000, 'right': 1000}),
                    ('complete_multipartite', {'sizes': [1, 0]}), ('grid', {'rows': 0, 'columns': 2}),
                    ('toroidal_grid', {'rows': 2, 'columns': 3}), ('ladder', {'rungs': 0}),
                    ('circular_ladder', {'rungs': 2}), ('balanced_tree', {'branching': 2, 'height': 30}),
                    ('ring_lattice', {'n': 5, 'degree': 3}), ('hypercube', {'dimension': 14}),
                    ('barbell', {'clique_size': 1, 'bridge_nodes': 0}),
                    ('lollipop', {'clique_size': 2, 'tail_nodes': -1}),
                    ('windmill', {'cliques': 0, 'clique_size': 3}), ('friendship', {'triangles': 0}),
                    ('erdos_renyi', {'n': 10, 'probability': float('nan'), 'seed': 0}),
                    ('erdos_renyi', {'n': 2000, 'probability': 0, 'seed': 0}),
                    ('fixed_edges', {'n': 4, 'edges': 7, 'seed': 0}),
                    ('small_world', {'n': 3000, 'degree': 4, 'probability': 1, 'seed': 0}),
                    ('small_world', {'n': 5, 'degree': 2, 'probability': True, 'seed': 0}),
                    ('fixed_edges', {'n': 5, 'edges': 3, 'seed': True})]
        for name, args in requests:
            with self.subTest(name=name, args=args), self.assertRaises(ValueError):
                g.generate(name, args)

    def test_generated_graph_runs_sir_experiment(self):
        snapshot = g.path(4)
        experiment = {'graph': snapshot, 'seed': 17, 'steps': 4,
                      'transmission_ppm': 1_000_000, 'recovery_ppm': 1_000_000,
                      'infected': [0], 'initial_vaccinated': [], 'vaccinations': []}
        result = sir.run(experiment)
        self.assertEqual(sir.summary(result)['ever_infected'], 4)
        self.assertEqual(sir.frames(result)[-1]['states'], ['R', 'R', 'R', 'R'])

    def test_replay_tamper_runtime_and_cli(self):
        args = {'n': 12, 'edges': 15, 'seed': 9}
        record = g.record('fixed_edges', args)
        self.assertEqual(g.inspect_record(record)['snapshot'], g.fixed_edges(**args))
        bad = copy.deepcopy(record['payload'])
        bad['parameters']['seed'] = 10
        with self.assertRaisesRegex(ValueError, 'replay'):
            g.inspect_record(wrap(bad))
        bad = copy.deepcopy(record['payload'])
        bad['python_version'] = '0.0'
        with self.assertRaisesRegex(ValueError, 'runtime'):
            g.inspect_record(wrap(bad))
        bad = copy.deepcopy(record)
        bad['payload']['parameters']['seed'] = 11
        with self.assertRaisesRegex(ValueError, 'digest'):
            g.inspect_record(bad)
        request = {'name': 'fixed_edges', 'parameters': args}
        def call(command, data):
            result = subprocess.run([sys.executable, '-m', 'tools.experiment.network_generators', command],
                                    input=json.dumps(data), text=True, capture_output=True, check=True)
            return json.loads(result.stdout)
        self.assertEqual(call('generate', request), g.fixed_edges(**args))
        self.assertEqual(call('inspect', call('record', request))['snapshot'], g.fixed_edges(**args))


if __name__ == '__main__':
    unittest.main()
