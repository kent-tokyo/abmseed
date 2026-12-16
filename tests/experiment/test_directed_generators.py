import unittest
from tools.experiment import directed_generators as g
from tools.experiment.network_snapshot import inspect


def graph(snapshot):
    data = inspect(snapshot)
    assert data['directed']
    return data['slots'], {tuple(edge) for edge in data['edges']}


class DirectedGeneratorsTest(unittest.TestCase):
    def test_paths_cycles_and_stars(self):
        cases = [
            (g.path(3), 3, {(0,1),(1,2)}),
            (g.bidirectional_path(3), 3, {(0,1),(1,0),(1,2),(2,1)}),
            (g.cycle(3), 3, {(0,1),(1,2),(2,0)}),
            (g.bidirectional_cycle(3), 3, {(0,1),(1,0),(1,2),(2,1),(2,0),(0,2)}),
            (g.out_star(2), 3, {(0,1),(0,2)}),
            (g.in_star(2), 3, {(1,0),(2,0)}),
            (g.bidirectional_star(2), 3, {(0,1),(1,0),(0,2),(2,0)}),
        ]
        for snapshot, nodes, edges in cases:
            with self.subTest(snapshot=snapshot): self.assertEqual(graph(snapshot), (nodes, edges))
        self.assertEqual(graph(g.path(0)), (0, set()))
        self.assertEqual(graph(g.cycle(2)), (2, {(0,1), (1,0)}))

    def test_complete_and_bipartite(self):
        self.assertEqual(graph(g.complete(2)), (2, {(0,1),(1,0)}))
        self.assertEqual(graph(g.transitive_tournament(3)), (3, {(0,1),(0,2),(1,2)}))
        out = {(0,2),(0,3),(1,2),(1,3)}
        reverse = {(b,a) for a,b in out}
        self.assertEqual(graph(g.out_bipartite(2,2)), (4, out))
        self.assertEqual(graph(g.in_bipartite(2,2)), (4, reverse))
        self.assertEqual(graph(g.bidirectional_bipartite(2,2)), (4, out | reverse))
        self.assertEqual(graph(g.out_bipartite(0,3)), (3, set()))

    def test_tree_grid_and_circulant(self):
        out = {(0,1),(0,2),(1,3),(1,4),(2,5),(2,6)}
        reverse = {(b,a) for a,b in out}
        self.assertEqual(graph(g.out_tree(2,2)), (7, out))
        self.assertEqual(graph(g.in_tree(2,2)), (7, reverse))
        self.assertEqual(graph(g.bidirectional_tree(2,2)), (7, out | reverse))
        self.assertEqual(graph(g.out_tree(4,0)), (1, set()))
        self.assertEqual(graph(g.grid(2,2)), (4, {(0,1),(0,2),(1,3),(2,3)}))
        self.assertEqual(graph(g.toroidal_grid(2,2)), (4, {(0,1),(0,2),(1,0),(1,3),(2,0),(2,3),(3,1),(3,2)}))
        self.assertEqual(graph(g.circulant(4,[1,2])), (4, {(i,(i+d)%4) for i in range(4) for d in (1,2)}))
        self.assertEqual(graph(g.circulant(1,[])), (1, set()))

    def test_random_graphs_are_reproducible_and_oriented(self):
        self.assertEqual(g.erdos_renyi(12,.25,99), g.erdos_renyi(12,.25,99))
        self.assertNotEqual(g.erdos_renyi(12,.25,99), g.erdos_renyi(12,.25,100))
        self.assertEqual(graph(g.erdos_renyi(3,1,0)), graph(g.complete(3)))
        self.assertEqual(graph(g.random_dag(3,1,0)), graph(g.transitive_tournament(3)))
        self.assertEqual(len(graph(g.random_dag(20,0,1))[1]), 0)
        self.assertTrue(all(a < b for a,b in graph(g.random_dag(80,.5,10))[1]))

    def test_validation_and_work_budgets(self):
        cases = [lambda: g.cycle(1), lambda: g.bidirectional_cycle(2), lambda: g.path(True),
                 lambda: g.toroidal_grid(1,3), lambda: g.grid(0,3),
                 lambda: g.circulant(3,[1,1]), lambda: g.circulant(3,[0]),
                 lambda: g.complete(1000), lambda: g.out_tree(100,100),
                 lambda: g.out_bipartite(501,500), lambda: g.erdos_renyi(2000,.1,1),
                 lambda: g.random_dag(3,float('nan'),0), lambda: g.random_dag(3,True,0),
                 lambda: g.erdos_renyi(3,.5,-1), lambda: g.out_star(10000)]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError): case()

    def test_snapshot_algorithm_integration(self):
        from tools.experiment import network_snapshot as ns
        dag = g.out_tree(2, 2)
        self.assertEqual(ns.shortest_path(dag, 0, 6), [0, 2, 6])
        self.assertIsNone(ns.shortest_path(dag, 6, 0))
        self.assertEqual(ns.topological_order(dag), [0, 1, 2, 3, 4, 5, 6])
        cyclic = g.cycle(4)
        self.assertIsNone(ns.topological_order(cyclic))
        self.assertEqual(ns.strong_components(cyclic), [[0, 1, 2, 3]])
