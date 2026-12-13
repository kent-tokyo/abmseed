import math
import unittest

from tools.experiment import network_snapshot as ns
from tools.experiment import undirected_generators as g


def edges(snapshot):
    value = ns.inspect(snapshot)
    return {tuple(edge) for edge in value['edges']}


def slots(snapshot): return ns.inspect(snapshot)['slots']


class UndirectedGeneratorsTests(unittest.TestCase):
    def test_01_path(self):
        self.assertEqual(edges(g.path(4)), {(0, 1), (1, 2), (2, 3)})
        self.assertEqual(slots(g.path(0)), 0)

    def test_02_cycle(self):
        graph = g.cycle(4)
        self.assertEqual(edges(graph), {(0, 1), (1, 2), (2, 3), (0, 3)})
        self.assertEqual(ns.shortest_path(graph, 0, 2), [0, 1, 2])

    def test_03_star(self):
        self.assertEqual(edges(g.star(3)), {(0, 1), (0, 2), (0, 3)})
        self.assertEqual(slots(g.star(0)), 1)

    def test_04_complete(self):
        graph = g.complete(5)
        self.assertEqual(len(edges(graph)), 10)
        self.assertEqual(len(ns.components(graph)), 1)

    def test_05_complete_bipartite(self):
        graph = g.complete_bipartite(2, 3)
        self.assertEqual(edges(graph), {(0, 2), (0, 3), (0, 4), (1, 2), (1, 3), (1, 4)})
        self.assertEqual(slots(g.complete_bipartite(0, 3)), 3)

    def test_06_wheel(self):
        graph = g.wheel(5)
        self.assertEqual(edges(graph), {(0, 1), (0, 2), (0, 3), (0, 4), (1, 2), (2, 3), (3, 4), (1, 4)})

    def test_07_ladder(self):
        self.assertEqual(edges(g.ladder(3)), {(0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5)})

    def test_08_circular_ladder(self):
        graph = g.circular_ladder(4)
        self.assertEqual(len(edges(graph)), 12)
        self.assertTrue({(0, 3), (4, 7)} <= edges(graph))

    def test_09_grid_and_wrapping(self):
        graph = g.grid(3, 2)
        self.assertEqual(edges(graph), {(0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5)})
        self.assertEqual(len(edges(g.grid(2, 2, periodic=True))), 4)
        self.assertEqual(edges(g.grid(1, 1, periodic=True)), set())

    def test_10_king_grid(self):
        self.assertEqual(edges(g.king_grid(2, 2)), edges(g.complete(4)))
        self.assertEqual(edges(g.king_grid(2, 2, periodic=True)), edges(g.complete(4)))
        self.assertEqual(len(edges(g.king_grid(3, 3))), 20)

    def test_11_balanced_tree(self):
        graph = g.balanced_tree(2, 2)
        self.assertEqual(edges(graph), {(0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)})
        self.assertEqual(edges(g.balanced_tree(1, 3)), edges(g.path(4)))
        self.assertEqual(slots(g.balanced_tree(4, 0)), 1)

    def test_12_hypercube(self):
        graph = g.hypercube(3)
        self.assertEqual(slots(graph), 8)
        self.assertEqual(len(edges(graph)), 12)
        self.assertEqual(len(ns.shortest_path(graph, 0, 7)), 4)
        self.assertEqual(slots(g.hypercube(0)), 1)

    def test_13_lollipop(self):
        self.assertEqual(edges(g.lollipop(3, 2)), {(0, 1), (0, 2), (1, 2), (2, 3), (3, 4)})

    def test_14_barbell(self):
        self.assertEqual(edges(g.barbell(3, 1)), {(0, 1), (0, 2), (1, 2), (2, 3), (3, 4), (4, 5), (4, 6), (5, 6)})
        self.assertIn((2, 3), edges(g.barbell(3, 0)))

    def test_15_windmill(self):
        graph = g.windmill(3, 3)
        self.assertEqual(slots(graph), 7)
        self.assertEqual(len(edges(graph)), 9)
        self.assertEqual(len(ns.components(graph)), 1)
        self.assertTrue(all((0, i) in edges(graph) for i in range(1, 7)))

    def test_16_ring_of_cliques(self):
        graph = g.ring_of_cliques(3, 3)
        self.assertEqual(slots(graph), 9)
        self.assertEqual(len(edges(graph)), 12)
        self.assertTrue({(0, 3), (3, 6), (0, 6)} <= edges(graph))

    def test_17_circulant(self):
        self.assertEqual(edges(g.circulant(5, [1])), edges(g.cycle(5)))
        self.assertEqual(edges(g.circulant(4, [2])), {(0, 2), (1, 3)})
        self.assertEqual(edges(g.circulant(5, [1, 4])), edges(g.cycle(5)))

    def test_18_erdos_renyi(self):
        self.assertEqual(edges(g.erdos_renyi(6, 0, 11)), set())
        self.assertEqual(edges(g.erdos_renyi(6, 1, 11)), edges(g.complete(6)))
        self.assertEqual(g.erdos_renyi(20, .4, 17), g.erdos_renyi(20, .4, '17'))

    def test_19_fixed_edge_random(self):
        for seed in range(20):
            graph = g.gnm_random(15, 30, seed)
            self.assertEqual(len(edges(graph)), 30)
            self.assertEqual(graph, g.gnm_random(15, 30, seed))
        self.assertEqual(edges(g.gnm_random(4, 6, 1)), edges(g.complete(4)))

    def test_20_watts_strogatz(self):
        base = g.watts_strogatz(10, 4, 0, 1)
        self.assertEqual(edges(base), edges(g.circulant(10, [1, 2])))
        for seed in range(20):
            graph = g.watts_strogatz(20, 4, 1, seed)
            self.assertEqual(len(edges(graph)), 40)
            self.assertEqual(graph, g.watts_strogatz(20, 4, 1, seed))

    def test_21_random_geometric(self):
        result = g.random_geometric(10, .3, 12)
        self.assertEqual(result, g.random_geometric(10, .3, 12))
        self.assertEqual(len(result['coordinates']), 10)
        for i in range(10):
            for j in range(i + 1, 10):
                self.assertEqual((i, j) in edges(result['snapshot']), math.dist(result['coordinates'][i], result['coordinates'][j]) <= .3)
        self.assertEqual(len(edges(g.random_geometric(6, 2, 1)['snapshot'])), 15)

    def test_snapshots_are_canonical_and_compatible(self):
        snapshots = [g.path(4), g.grid(2, 2), g.gnm_random(5, 3, 0), g.random_geometric(5, .5, 0)['snapshot']]
        for graph in snapshots:
            value = ns.inspect(graph)
            self.assertFalse(value['directed'])
            self.assertEqual(value['removed'], [])
            self.assertTrue(all(a < b for a, b in value['edges']))
            self.assertEqual(value['edges'], sorted(value['edges']))

    def test_optional_networkx_reference(self):
        try:
            import networkx as nx
        except ImportError:
            self.skipTest('networkx is not installed')
        references = [
            (g.path(6), nx.path_graph(6)),
            (g.cycle(6), nx.cycle_graph(6)),
            (g.star(5), nx.star_graph(5)),
            (g.complete(6), nx.complete_graph(6)),
            (g.complete_bipartite(2, 4), nx.complete_bipartite_graph(2, 4)),
            (g.wheel(6), nx.wheel_graph(6)),
            (g.ladder(4), nx.ladder_graph(4)),
            (g.circular_ladder(4), nx.circular_ladder_graph(4)),
            (g.balanced_tree(2, 3), nx.balanced_tree(2, 3)),
            (g.hypercube(3), nx.convert_node_labels_to_integers(nx.hypercube_graph(3), ordering='sorted')),
            (g.lollipop(4, 3), nx.lollipop_graph(4, 3)),
            (g.barbell(4, 2), nx.barbell_graph(4, 2)),
            (g.circulant(8, [1, 2]), nx.circulant_graph(8, [1, 2])),
        ]
        for actual, expected in references:
            with self.subTest(nodes=expected.number_of_nodes(), edges=expected.number_of_edges()):
                self.assertEqual(slots(actual), expected.number_of_nodes())
                self.assertEqual(edges(actual), {tuple(sorted(pair)) for pair in expected.edges})

    def test_invalid_parameters_and_resource_limits(self):
        calls = [lambda: g.path(True), lambda: g.cycle(2), lambda: g.star(-1), lambda: g.complete(500),
                 lambda: g.complete_bipartite(1000, 1000), lambda: g.wheel(3), lambda: g.ladder(1),
                 lambda: g.circular_ladder(2), lambda: g.grid(0, 1), lambda: g.grid(2, 2, periodic=1),
                 lambda: g.balanced_tree(10, 10), lambda: g.hypercube(13), lambda: g.lollipop(1, 2),
                 lambda: g.barbell(2, -1), lambda: g.windmill(5000, 5), lambda: g.ring_of_cliques(2, 3),
                 lambda: g.circulant(5, [1, 1]), lambda: g.erdos_renyi(4, float('nan'), 1),
                 lambda: g.erdos_renyi(2000, .1, 1), lambda: g.gnm_random(4, 7, 1),
                 lambda: g.watts_strogatz(10, 3, .2, 1), lambda: g.watts_strogatz(1000, 4, .2, 1),
                 lambda: g.random_geometric(3, -1, 1), lambda: g.gnm_random(3, 2, '01')]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_all_random_models_reject_noncanonical_seed(self):
        calls = [lambda: g.erdos_renyi(4, .5, True), lambda: g.gnm_random(4, 2, '-1'),
                 lambda: g.watts_strogatz(5, 2, .5, 2**64), lambda: g.random_geometric(3, .5, '01')]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()


if __name__ == '__main__': unittest.main()
