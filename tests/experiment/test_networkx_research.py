import importlib.util
import math
import unittest
from tools.experiment import networkx_research as r
from tools.experiment import network_snapshot as ns


def snap(nodes, edges, directed=False, removed=None):
    return ns.create(directed, nodes, removed or [], edges)


class ContractTest(unittest.TestCase):
    def test_graph_limits_and_direction_before_optional_import(self):
        empty = snap(0, [])
        huge = snap(501, [])
        directed = snap(2, [[0,1]], True)
        with self.assertRaises(ValueError): r.pagerank(empty)
        with self.assertRaises(ValueError): r.eigenvector_centrality(huge)
        with self.assertRaises(ValueError): r.k_truss(directed, 3)
        with self.assertRaises(ValueError): r.maximal_cliques(empty)


@unittest.skipUnless(importlib.util.find_spec('networkx'), 'optional networkx is not installed')
class NetworkXResearchTest(unittest.TestCase):
    def setUp(self):
        self.path = snap(4, [[0,1],[1,2],[2,3]])
        self.triangles = snap(5, [[0,1],[0,2],[1,2],[1,3],[2,3],[3,4]])
        self.directed = snap(4, [[0,1],[1,2],[2,3]], True)

    @unittest.skipUnless(importlib.util.find_spec('scipy'), 'pagerank and HITS require scipy')
    def test_pagerank_and_hits(self):
        ranks = r.pagerank(self.directed)
        self.assertAlmostEqual(sum(x['value'] for x in ranks), 1)
        self.assertGreater(ranks[-1]['value'], ranks[0]['value'])
        result = r.hits(self.directed)
        for scores in result.values():
            self.assertEqual([x['node'] for x in scores], [0,1,2,3])
            self.assertTrue(all(math.isfinite(x['value']) for x in scores))

    def test_centrality_and_reaching(self):
        for func in (r.eigenvector_centrality, r.katz_centrality, r.load_centrality):
            scores = func(self.path)
            self.assertEqual([x['node'] for x in scores], [0,1,2,3])
            self.assertGreater(scores[1]['value'], scores[0]['value'])
        self.assertAlmostEqual(r.local_reaching(self.directed, 0), 1)
        self.assertAlmostEqual(r.local_reaching(self.directed, 3), 0)
        self.assertAlmostEqual(r.global_reaching(self.directed), 2/3)
        self.assertLessEqual(len(r.voterank(self.path, 2)), 2)
        with self.assertRaises(ValueError): r.local_reaching(self.directed, 9)

    def test_cliques_truss_and_communities(self):
        self.assertEqual(r.maximal_cliques(self.triangles), [[0,1,2], [1,2,3], [3,4]])
        self.assertEqual([x['count'] for x in r.clique_memberships(self.triangles)], [1,2,2,2,1])
        result = ns.inspect(r.k_truss(self.triangles, 3))
        self.assertEqual(result['slots'], 5)
        self.assertEqual(result['edges'], [[0,1],[0,2],[1,2],[1,3],[2,3]])
        for partition in (r.greedy_communities(self.triangles), r.label_propagation(self.triangles, 2), r.louvain(self.triangles, 2)):
            self.assertEqual(sorted(sum(partition, [])), [0,1,2,3,4])
        self.assertEqual(r.louvain(self.triangles, 2), r.louvain(self.triangles, 2))
        self.assertEqual(r.label_propagation(self.triangles, 2), r.label_propagation(self.triangles, 2))

    def test_connectivity_cuts_and_components(self):
        self.assertEqual(r.edge_connectivity(self.path), 1)
        self.assertEqual(r.node_connectivity(self.path), 1)
        self.assertEqual(len(r.minimum_edge_cut(self.path)), 1)
        self.assertEqual(len(r.minimum_node_cut(self.path)), 1)
        self.assertEqual(r.biconnected_components(self.path), [[0,1],[1,2],[2,3]])
        dom = set(r.dominating_set(self.path))
        self.assertTrue(all(n in dom or any(abs(n-d)==1 for d in dom) for n in range(4)))
        disconnected = snap(3, [[0,1]])
        for fn in (r.edge_connectivity, r.node_connectivity, r.minimum_edge_cut, r.minimum_node_cut):
            with self.assertRaises(ValueError): fn(disconnected)

    def test_removed_ids_and_limits(self):
        graph = snap(5, [[0,2],[2,4]], removed=[1,3])
        scores = r.katz_centrality(graph)
        self.assertEqual([x['node'] for x in scores], [0,2,4])
        self.assertEqual(ns.inspect(r.k_truss(graph, 2))['removed'], [1,3])
        for fn in (r.greedy_communities, lambda x: r.louvain(x, 2), r.hits):
            with self.assertRaises(ValueError): fn(snap(2, []))
        with self.assertRaises(ValueError): r.label_propagation(self.path, -1)
        with self.assertRaises(ValueError): r.maximal_cliques(snap(31, []))
        with self.assertRaises(ValueError): r.global_reaching(snap(1, [], True))
