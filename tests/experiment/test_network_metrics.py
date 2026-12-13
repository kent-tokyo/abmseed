import itertools
import json
import math
import subprocess
import sys
import unittest

from tools.experiment import network_metrics as m
from tools.experiment import network_snapshot as ns


def graph(nodes, edges, directed=False, removed=None):
    return ns.create(directed, nodes, removed or [], [list(e) for e in edges])


class NetworkMetrics(unittest.TestCase):
    def test_path_distances_and_centralities(self):
        g = graph(4, [(0, 1), (1, 2), (2, 3)])
        self.assertEqual([r['eccentricity'] for r in m.eccentricities(g)], [3, 2, 2, 3])
        self.assertEqual((m.radius(g), m.diameter(g), m.center(g), m.periphery(g)), (2, 3, [1, 2], [0, 3]))
        self.assertAlmostEqual(m.average_shortest_path(g), 5 / 3)
        self.assertAlmostEqual(m.global_efficiency(g), 13 / 18)
        self.assertEqual([r['centrality'] for r in m.betweenness(g)], [0, 2, 2, 0])
        self.assertEqual([r['centrality'] for r in m.edge_betweenness(g)], [3, 4, 3])
        self.assertAlmostEqual(m.closeness(g)[0]['centrality'], .5)
        self.assertAlmostEqual(m.harmonic_closeness(g)[0]['centrality'], 11 / 18)
        self.assertEqual(m.degree_histogram(g), [{'degree': 1, 'count': 2}, {'degree': 2, 'count': 2}])
        self.assertEqual([x['centrality'] for x in m.degree_centrality(g)], [1/3, 2/3, 2/3, 1/3])
        self.assertAlmostEqual(m.degree_assortativity(g), -.5)
        self.assertEqual(m.transitivity(g), 0)

    def test_cut_partition_and_similarity(self):
        g = graph(4, [(0, 1), (0, 2), (1, 2), (2, 3)])
        self.assertAlmostEqual(m.transitivity(g), .6)
        self.assertEqual(m.cut_size(g, [0, 1, 2]), 1)
        self.assertEqual(m.conductance(g, [0, 1, 2]), 1)
        self.assertAlmostEqual(m.modularity(g, [[0, 1], [2, 3]]), 0)
        self.assertEqual(m.common_neighbors(g, 0, 3), [2])
        self.assertAlmostEqual(m.jaccard(g, 0, 3), .5)
        self.assertAlmostEqual(m.adamic_adar(g, 0, 3), 1 / math.log(3))
        self.assertAlmostEqual(m.resource_allocation(g, 0, 3), 1 / 3)
        self.assertEqual(m.preferential_attachment(g, 0, 3), 2)
        for subset in ([], [0, 0], [0, 1, 2, 3], [False], [9]):
            with self.subTest(subset=subset), self.assertRaises(ValueError):
                m.cut_size(g, subset)
        for groups in ([], [[0], [0, 1, 2, 3]], [[0], [1]], [[False], [1, 2, 3]]):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                m.modularity(g, groups)
        with self.assertRaises(ValueError):
            m.jaccard(g, 0, 0)

    def test_directed_disconnected_and_removed(self):
        g = graph(5, [(0, 1), (1, 2)], directed=True, removed=[3])
        self.assertEqual([r['node'] for r in m.eccentricities(g)], [0, 1, 2, 4])
        self.assertEqual([r['eccentricity'] for r in m.eccentricities(g)], [None]*4)
        self.assertIsNone(m.radius(g))
        self.assertIsNone(m.diameter(g))
        self.assertIsNone(m.center(g))
        self.assertIsNone(m.periphery(g))
        self.assertIsNone(m.average_shortest_path(g))
        self.assertAlmostEqual(m.global_efficiency(g), 2.5 / 12)
        self.assertAlmostEqual(m.closeness(g, 'out')[0]['centrality'], 4/9)
        self.assertAlmostEqual(m.closeness(g, 'in')[2]['centrality'], 4/9)
        self.assertEqual([r['centrality'] for r in m.betweenness(g)], [0, 1, 0, 0])
        self.assertEqual([r['centrality'] for r in m.edge_betweenness(g)], [2, 2])
        for fn, args in ((m.cut_size, ([0],)), (m.modularity, ([[0, 1, 2, 4]],)),
                         (m.transitivity, ()), (m.jaccard, (0, 1)), (m.degree_assortativity, ())):
            with self.subTest(fn=fn), self.assertRaises(ValueError):
                fn(g, *args)
        for fn in (m.closeness, m.harmonic_closeness, m.degree_centrality, m.degree_histogram):
            with self.assertRaises(ValueError):
                fn(g, 'wrong')

    def test_edge_cases_and_ties(self):
        empty = graph(0, [])
        self.assertEqual(m.eccentricities(empty), [])
        self.assertIsNone(m.radius(empty))
        self.assertIsNone(m.global_efficiency(empty))
        one = graph(1, [])
        self.assertEqual(m.radius(one), 0)
        self.assertEqual(m.center(one), [0])
        self.assertIsNone(m.average_shortest_path(one))
        self.assertIsNone(m.transitivity(one))
        isolated = graph(2, [])
        self.assertIsNone(m.jaccard(isolated, 0, 1))
        self.assertIsNone(m.conductance(isolated, [0]))
        self.assertIsNone(m.modularity(isolated, [[0], [1]]))
        cycle = graph(4, [(0, 1), (1, 2), (2, 3), (0, 3)])
        self.assertIsNone(m.degree_assortativity(cycle))
        for row in m.betweenness(cycle):
            self.assertEqual(row['centrality'], .5)
        for row in m.edge_betweenness(cycle):
            self.assertEqual(row['centrality'], 2)

    def test_direction_and_cut_consistency(self):
        directed = graph(4, [(0, 1), (0, 2), (2, 3)], directed=True)
        reversed_graph = graph(4, [(1, 0), (2, 0), (3, 2)], directed=True)
        for operation in (m.closeness, m.harmonic_closeness, m.degree_centrality, m.degree_histogram):
            with self.subTest(operation=operation.__name__):
                self.assertEqual(operation(directed, 'in'), operation(reversed_graph, 'out'))
                with self.assertRaisesRegex(ValueError, 'direction must be out or in'):
                    operation(directed, 'bad')
        undirected = graph(4, [(0, 1), (1, 2), (2, 3)])
        self.assertEqual(m.cut_size(undirected, [0, 1]), m.cut_size(undirected, [2, 3]))
        self.assertEqual(m.conductance(undirected, [0, 1]), m.conductance(undirected, [2, 3]))
        self.assertEqual(m.center(undirected), [1, 2])
        self.assertEqual(m.periphery(undirected), [0, 3])

    def test_brandes_against_enumerated_shortest_paths(self):
        # Enumerate all simple paths independently for each pair on every
        # four-node undirected graph, including disconnected and tied cases.
        possible = list(itertools.combinations(range(4), 2))
        for mask in range(1 << len(possible)):
            edges = [edge for i, edge in enumerate(possible) if mask & (1 << i)]
            g = graph(4, edges)
            adjacency = {n: set() for n in range(4)}
            for a, b in edges:
                adjacency[a].add(b)
                adjacency[b].add(a)
            vertex = [0.0] * 4
            edge_score = {edge: 0.0 for edge in edges}
            for source, target in itertools.combinations(range(4), 2):
                paths = []
                def walk(path):
                    if path[-1] == target:
                        paths.append(path)
                        return
                    for neighbor in adjacency[path[-1]] - set(path):
                        walk(path + [neighbor])
                walk([source])
                if not paths:
                    continue
                length = min(len(path) for path in paths)
                shortest = [path for path in paths if len(path) == length]
                for path in shortest:
                    for node in path[1:-1]:
                        vertex[node] += 1 / len(shortest)
                    for a, b in zip(path, path[1:]):
                        edge_score[tuple(sorted((a, b)))] += 1 / len(shortest)
            for row in m.betweenness(g):
                self.assertAlmostEqual(row['centrality'], vertex[row['node']], msg=str(edges))
            for row in m.edge_betweenness(g):
                self.assertAlmostEqual(row['centrality'], edge_score[(row['source'], row['target'])], msg=str(edges))

    def test_cli_all_operations(self):
        g = graph(3, [(0, 1), (1, 2)])
        ops = ('eccentricities', 'radius', 'diameter', 'center', 'periphery', 'average-shortest-path',
               'global-efficiency', 'closeness', 'harmonic-closeness', 'betweenness', 'edge-betweenness',
               'degree-centrality', 'degree-histogram', 'degree-assortativity', 'transitivity', 'cut-size',
               'conductance', 'modularity', 'common-neighbors', 'jaccard', 'adamic-adar',
               'resource-allocation', 'preferential-attachment')
        for op in ops:
            request = {'snapshot': g}
            if op in ('cut-size', 'conductance'):
                request['nodes'] = [0]
            if op == 'modularity':
                request['groups'] = [[0, 1], [2]]
            if op in ('common-neighbors', 'jaccard', 'adamic-adar', 'resource-allocation', 'preferential-attachment'):
                request.update(a=0, b=2)
            with self.subTest(op=op):
                p = subprocess.run([sys.executable, '-m', 'tools.experiment.network_metrics', op],
                                   input=json.dumps(request), text=True, capture_output=True, check=True)
                json.loads(p.stdout)


if __name__ == '__main__':
    unittest.main()
