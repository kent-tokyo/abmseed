import copy
import json
import subprocess
import sys
import unittest

from tools.experiment import network_interventions as ni
from tools.experiment import network_snapshot as ns
from tools.experiment import network_sir as sir
from tools.experiment.digest import wrap


def graph():
    return ns.create(False, 7, [6], [[0, 1], [0, 2], [1, 2], [2, 3], [3, 4]])


def state(snapshot):
    v = ns.inspect(snapshot)
    return v['removed'], set(map(tuple, v['edges']))


class NetworkInterventions(unittest.TestCase):
    def test_all_operations_and_invariants(self):
        cases = [
            ('remove_nodes', {'nodes': [0]}), ('isolate_nodes', {'nodes': [2]}),
            ('remove_random_nodes', {'count': 2, 'seed': 1}), ('sample_nodes', {'count': 3, 'seed': 1}),
            ('remove_high_degree', {'count': 2}), ('remove_low_degree', {'count': 2}),
            ('isolate_high_degree', {'count': 1}), ('remove_adaptive_high_degree', {'count': 2}),
            ('remove_below_degree', {'minimum': 2}), ('remove_above_degree', {'maximum': 2}),
            ('remove_isolates', {}), ('largest_component', {}), ('ego_network', {'node': 1, 'hops': 1}),
            ('remove_random_edges', {'count': 2, 'seed': 1}), ('sample_edges', {'count': 2, 'seed': 1}),
            ('remove_incident_edges', {'nodes': [0]}), ('remove_between_groups', {'group_a': [0, 1], 'group_b': [2, 3]}),
            ('remove_within_group', {'nodes': [0, 1, 2]}), ('add_clique', {'nodes': [0, 3, 4]}),
            ('add_between_groups', {'group_a': [0, 1], 'group_b': [3, 4]}), ('connect_components', {}),
            ('add_random_edges', {'count': 2, 'seed': 1}), ('close_triangles', {'count': 2, 'seed': 1}),
        ]
        self.assertEqual({name for name, _ in cases}, set(ni._NAMES))
        original = graph()
        for name, params in cases:
            with self.subTest(name=name):
                result = ni.apply(original, name, params)
                value = ns.inspect(result)
                self.assertEqual(value['slots'], 7)
                self.assertIn(6, value['removed'])
                self.assertEqual(result, ni.apply(original, name, params))
                self.assertTrue(all(a < b and a not in value['removed'] and b not in value['removed']
                                    for a, b in value['edges']))
        self.assertEqual(original, graph())

    def test_node_removal_quarantine_and_ego(self):
        s = graph()
        self.assertEqual(state(ni.remove_high_degree(s, 2))[0], [0, 2, 6])
        self.assertEqual(state(ni.remove_low_degree(s, 2))[0], [4, 5, 6])
        removed, edges = state(ni.isolate_high_degree(s, 1))
        self.assertEqual(removed, [6])
        self.assertEqual(edges, {(0, 1), (3, 4)})
        self.assertEqual(state(ni.remove_isolates(s))[0], [5, 6])
        self.assertEqual(state(ni.largest_component(s))[0], [5, 6])
        self.assertEqual(state(ni.ego_network(s, 1, 1))[0], [3, 4, 5, 6])
        self.assertEqual(state(ni.ego_network(s, 1, 0))[0], [0, 2, 3, 4, 5, 6])
        # Adaptive removal recalculates after each deletion; fixed ranking does not.
        v = ns.create(False, 7, [], [[0, 1], [0, 2], [0, 3], [1, 2], [4, 5], [4, 6]])
        self.assertNotEqual(ni.remove_high_degree(v, 2), ni.remove_adaptive_high_degree(v, 2))

    def test_edge_interventions(self):
        s = graph()
        self.assertEqual(state(ni.remove_between_groups(s, [0, 1], [2, 3]))[1], {(0, 1), (2, 3), (3, 4)})
        self.assertEqual(state(ni.remove_within_group(s, [0, 1, 2]))[1], {(2, 3), (3, 4)})
        self.assertEqual(state(ni.add_clique(s, [0, 3, 4]))[1] - state(s)[1], {(0, 3), (0, 4)})
        self.assertEqual(len(state(ni.add_between_groups(s, [0, 1], [3, 4]))[1]), 9)
        self.assertEqual(state(ni.connect_components(s))[1] - state(s)[1], {(0, 5)})
        closure = state(ni.close_triangles(s, 2, 7))[1] - state(s)[1]
        self.assertEqual(closure, {(0, 3), (1, 3)})
        self.assertEqual(len(state(ni.add_random_edges(s, 3, 9))[1]), 8)
        self.assertEqual(len(state(ni.sample_edges(s, 2, 9))[1]), 2)

    def test_validation_and_empty_graph(self):
        s = graph()
        bad = [('remove_nodes', {'nodes': [6]}), ('remove_nodes', {'nodes': [True]}),
               ('isolate_nodes', {'nodes': [0, 0]}), ('sample_nodes', {'count': 7, 'seed': 1}),
               ('sample_edges', {'count': -1, 'seed': 1}), ('remove_random_nodes', {'count': 1, 'seed': True}),
               ('remove_between_groups', {'group_a': [1], 'group_b': [1]}),
               ('add_between_groups', {'group_a': [2], 'group_b': [2]}),
               ('ego_network', {'node': 6, 'hops': 1}), ('ego_network', {'node': 1, 'hops': True}),
               ('close_triangles', {'count': 50, 'seed': 1}), ('add_random_edges', {'count': 999, 'seed': 1})]
        for name, params in bad:
            with self.subTest(name=name), self.assertRaises(ValueError):
                ni.apply(s, name, params)
        directed = ns.create(True, 2, [], [[0, 1]])
        with self.assertRaises(ValueError):
            ni.remove_isolates(directed)
        empty = ns.create(False, 0, [], [])
        self.assertEqual(ni.connect_components(empty), empty)
        self.assertEqual(ni.largest_component(empty), empty)

    def test_sampling_complements_and_validation_order(self):
        source = graph()
        original_nodes = set(range(6))
        original_edges = state(source)[1]
        for count in (0, 1, 5):
            with self.subTest(count=count):
                removed_nodes = set(state(ni.remove_random_nodes(source, count, 17))[0]) - {6}
                retained_nodes = original_nodes - (set(state(ni.sample_nodes(source, count, 17))[0]) - {6})
                self.assertEqual(removed_nodes, retained_nodes)
                self.assertEqual(original_edges - state(ni.remove_random_edges(source, count, 17))[1],
                                 state(ni.sample_edges(source, count, 17))[1])
        for operation in (ni.remove_random_nodes, ni.sample_nodes, ni.remove_random_edges, ni.sample_edges):
            with self.subTest(operation=operation.__name__):
                with self.assertRaisesRegex(ValueError, 'seed must fit u64'):
                    operation(source, -1, True)

    def test_records_cli_and_sir(self):
        s = graph()
        params = {'nodes': [2]}
        receipt = ni.record(s, 'isolate_nodes', params)
        self.assertEqual(ni.inspect_record(receipt)['result'], ni.isolate_nodes(s, [2]))
        forged = copy.deepcopy(receipt['payload'])
        forged['parameters']['nodes'] = [3]
        with self.assertRaisesRegex(ValueError, 'replay'):
            ni.inspect_record(wrap(forged))
        forged = copy.deepcopy(receipt)
        forged['payload']['parameters']['nodes'] = [3]
        with self.assertRaisesRegex(ValueError, 'digest'):
            ni.inspect_record(forged)
        request = {'snapshot': s, 'name': 'isolate_nodes', 'parameters': params}
        def call(command, data):
            p = subprocess.run([sys.executable, '-m', 'tools.experiment.network_interventions', command],
                               input=json.dumps(data), text=True, capture_output=True, check=True)
            return json.loads(p.stdout)
        self.assertEqual(call('apply', request), ni.isolate_nodes(s, [2]))
        self.assertEqual(call('inspect', call('record', request))['result'], ni.isolate_nodes(s, [2]))
        spec = {'graph': ni.isolate_nodes(s, [2]), 'seed': 17, 'steps': 3,
                'transmission_ppm': 1_000_000, 'recovery_ppm': 1_000_000,
                'infected': [0], 'initial_vaccinated': [], 'vaccinations': []}
        self.assertEqual(sir.summary(sir.run(spec))['ever_infected'], 2)


if __name__ == '__main__':
    unittest.main()
