import copy
import random
import unittest
from tools.experiment import directed_interventions as d, network_snapshot as ns


class DirectedInterventionsTest(unittest.TestCase):
    def setUp(self):
        self.snapshot = ns.create(True, 5, [4], [[0,1],[1,0],[1,2],[2,3],[3,1],[0,3]])
        self.edges = {(0,1),(1,0),(1,2),(2,3),(3,1),(0,3)}

    def check(self, result, edges, removed=(4,)):
        data = ns.inspect(result)
        self.assertTrue(data['directed'])
        self.assertEqual(data['slots'], 5)
        self.assertEqual(data['removed'], list(removed))
        self.assertEqual(set(map(tuple, data['edges'])), edges)

    def test_node_operations(self):
        self.check(d.remove_nodes(self.snapshot, [1]), {(2,3),(0,3)}, (1,4))
        self.check(d.isolate_nodes(self.snapshot, [1]), {(2,3),(0,3)})
        self.check(d.suppress_incoming(self.snapshot, [1]), {(1,0),(1,2),(2,3),(0,3)})
        self.check(d.suppress_outgoing(self.snapshot, [1]), {(0,1),(2,3),(3,1),(0,3)})
        self.check(d.remove_high_in_degree(self.snapshot, 1), {(2,3),(0,3)}, (1,4))
        self.check(d.remove_high_out_degree(self.snapshot, 1), {(1,2),(2,3),(3,1)}, (0,4))
        self.check(d.isolate_high_in_degree(self.snapshot, 1), {(2,3),(0,3)})
        self.check(d.isolate_high_out_degree(self.snapshot, 1), {(1,2),(2,3),(3,1)})

    def test_group_operations(self):
        self.check(d.suppress_between(self.snapshot, [0,3], [1,2]), self.edges-{(0,1),(3,1)})
        self.check(d.suppress_within(self.snapshot, [0,1,2]), self.edges-{(0,1),(1,0),(1,2)})
        self.check(d.add_between(self.snapshot, [2], [0,1]), self.edges | {(2,0),(2,1)})
        self.check(d.reverse_within(self.snapshot, [0,1,2]), self.edges-{(1,2)} | {(2,1)})

    def test_arc_operations(self):
        self.check(d.reciprocate(self.snapshot), self.edges | {(b,a) for a,b in self.edges})
        self.check(d.keep_reciprocal(self.snapshot), {(0,1),(1,0)})
        self.check(d.drop_reciprocal(self.snapshot), self.edges-{(0,1),(1,0)})
        self.check(d.reverse_selected(self.snapshot, [[2,3]]), self.edges-{(2,3)} | {(3,2)})
        self.check(d.remove_arcs(self.snapshot, [[2,3]]), self.edges-{(2,3)})
        self.check(d.add_arcs(self.snapshot, [[3,2]]), self.edges | {(3,2)})
        self.assertEqual(d.reverse_selected(self.snapshot, [[0,1],[1,0]]), self.snapshot)

    def test_random_operations(self):
        seed = 123
        selected_nodes = set(random.Random(seed).sample([0,1,2,3], 2))
        selected_edges = set(random.Random(seed).sample(sorted(self.edges), 2))
        remaining = set(range(4))-selected_nodes
        self.check(d.remove_random_nodes(self.snapshot, 2, seed), {(a,b) for a,b in self.edges if a in remaining and b in remaining}, tuple(sorted(selected_nodes | {4})))
        self.check(d.remove_random_arcs(self.snapshot, 2, seed), self.edges-selected_edges)
        self.assertEqual(d.remove_random_arcs(self.snapshot, 2, seed), d.remove_random_arcs(self.snapshot, 2, seed))

    def test_validation_atomicity_and_direction(self):
        original = copy.deepcopy(self.snapshot)
        invalid = [lambda: d.remove_nodes(self.snapshot, [4]), lambda: d.remove_nodes(self.snapshot, [1,1]),
                   lambda: d.isolate_nodes(self.snapshot, [True]), lambda: d.suppress_between(self.snapshot, [0], [0]),
                   lambda: d.add_between(self.snapshot, [0], [9]), lambda: d.remove_arcs(self.snapshot, [[3,2]]),
                   lambda: d.add_arcs(self.snapshot, [[0,1]]), lambda: d.add_arcs(self.snapshot, [[0,0]]),
                   lambda: d.add_arcs(self.snapshot, [[2,0],[2,0]]), lambda: d.reverse_selected(self.snapshot, [[0,1]]),
                   lambda: d.remove_random_arcs(self.snapshot, 7, 0), lambda: d.remove_random_nodes(self.snapshot, 1, -1),
                   lambda: d.isolate_high_out_degree(self.snapshot, True), lambda: d.reciprocate(ns.create(False, 2, [], [[0,1]]))]
        for call in invalid:
            with self.subTest(call=call), self.assertRaises(ValueError): call()
        self.assertEqual(self.snapshot, original)
        self.assertEqual(d.remove_nodes(self.snapshot, []), original)
        self.assertEqual(d.remove_random_arcs(self.snapshot, 0, 2), original)

    def test_reciprocity_partition_and_snapshot_traversal(self):
        keep = set(map(tuple, ns.inspect(d.keep_reciprocal(self.snapshot))['edges']))
        drop = set(map(tuple, ns.inspect(d.drop_reciprocal(self.snapshot))['edges']))
        self.assertEqual(keep | drop, self.edges)
        self.assertFalse(keep & drop)
        result = d.suppress_outgoing(self.snapshot, [1])
        self.assertIsNone(ns.shortest_path(result, 1, 2))
        self.assertEqual(ns.shortest_path(self.snapshot, 1, 2), [1,2])
