import csv
import io
import unittest

from abmseed import DirectedGraph, Graph
from abmseed.mixing import Mixing


class MixingTest(unittest.TestCase):
    def setUp(self):
        self.mix = Mixing(['A', 'A', 'B', 'B', 'C', None], [(0, 1), (1, 2), (2, 3)])

    def test_counts_and_matrix(self):
        m = self.mix
        self.assertEqual(m.nodes(), [0, 1, 2, 3, 4])
        self.assertEqual(m.groups(), ['A', 'B', 'C'])
        self.assertEqual(m.group_counts(), {'A': 2, 'B': 2, 'C': 1})
        self.assertEqual(m.edge_count(), 3)
        self.assertEqual(m.mixing_counts(), {'A': {'A': 2, 'B': 1, 'C': 0}, 'B': {'A': 1, 'B': 2, 'C': 0}, 'C': {'A': 0, 'B': 0, 'C': 0}})
        self.assertEqual(m.mixing_proportions()['A']['A'], 1 / 3)
        self.assertEqual(m.outgoing_shares(), {'A': .5, 'B': .5, 'C': 0})
        self.assertEqual(m.incoming_shares(), m.outgoing_shares())

    def test_global_metrics(self):
        m = self.mix
        self.assertEqual(m.within_edges(), 2)
        self.assertEqual(m.between_edges(), 1)
        self.assertEqual(m.within_fraction(), 2 / 3)
        self.assertEqual(m.between_fraction(), 1 / 3)
        self.assertEqual(m.expected_within_fraction(), .5)
        self.assertEqual(m.nominal_assortativity(), 1 / 3)
        self.assertEqual(m.modularity(), 1 / 6)
        self.assertEqual(m.ei_index(), -1 / 3)

    def test_group_metrics(self):
        m = self.mix
        self.assertEqual(m.group_ei('A'), 0)
        self.assertEqual(m.exposure('A'), {'A': 2 / 3, 'B': 1 / 3, 'C': 0})
        self.assertEqual(m.group_internal_edges('A'), 1)
        self.assertEqual(m.group_external_edges('A'), 1)
        self.assertEqual(m.group_internal_density('A'), 1)
        self.assertEqual(m.group_external_density('A', 'B'), .25)
        self.assertEqual(m.group_out_volume('A'), 3)
        self.assertEqual(m.group_in_volume('A'), 3)
        self.assertEqual(m.group_representation('A'), .4)
        self.assertAlmostEqual(m.coleman_homophily('A'), 4 / 9)

    def test_node_metrics(self):
        m = self.mix
        self.assertEqual(m.node_internal_degree(1), 1)
        self.assertEqual(m.node_external_degree(1), 1)
        self.assertEqual(m.node_same_neighbor_fraction(1), .5)
        self.assertEqual(m.group_average_same_neighbor_fraction('A'), {'mean': .75, 'eligible': 2, 'isolated': 0})
        self.assertEqual(m.group_average_same_neighbor_fraction('C'), {'mean': None, 'eligible': 0, 'isolated': 1})

    def test_directed_and_reciprocal_edges(self):
        m = Mixing(['A', 'A', 'B'], [(0, 1), (1, 0), (1, 2)], directed=True)
        self.assertEqual(m.mixing_counts(), {'A': {'A': 2, 'B': 1}, 'B': {'A': 0, 'B': 0}})
        self.assertEqual(m.group_internal_density('A'), 1)
        self.assertEqual(m.group_external_density('A', 'B'), .5)
        self.assertEqual(m.group_external_density('B', 'A'), 0)
        self.assertEqual(m.node_internal_degree(0, 'total'), 2)
        self.assertEqual(m.node_external_degree(2, 'in'), 1)
        self.assertEqual(m.group_ei('A'), -1 / 3)
        self.assertIsNone(m.exposure('B'))
        self.assertEqual(m.incoming_shares(), {'A': 2 / 3, 'B': 1 / 3})
        self.assertEqual(m.nominal_assortativity(), 0.0)

    def test_undefined(self):
        m = Mixing(['A', 'B'], [])
        for method in (m.mixing_proportions, m.outgoing_shares, m.incoming_shares, m.within_fraction, m.between_fraction, m.expected_within_fraction, m.nominal_assortativity, m.modularity, m.ei_index):
            self.assertIsNone(method())
        self.assertIsNone(m.group_ei('A'))
        self.assertIsNone(m.exposure('A'))
        self.assertIsNone(m.group_internal_density('A'))
        self.assertIsNone(m.node_same_neighbor_fraction(0))
        self.assertIsNone(m.coleman_homophily('A'))
        self.assertIsNone(Mixing(['A', 'A'], [(0, 1)]).nominal_assortativity())
        self.assertIsNone(Mixing(['A', 'A'], [(0, 1)]).coleman_homophily('A'))

    def test_graph_snapshot_and_removed_ids(self):
        for graph in (Graph(), DirectedGraph()):
            for _ in range(4):
                graph.add_node()
            graph.remove_node(1)
            graph.add_edge(0, 2)
            graph.add_edge(2, 3)
            m = Mixing.from_graph(graph, ['A', None, 'B', 'A'])
            self.assertEqual(m.nodes(), [0, 2, 3])
            self.assertEqual(m.edge_count(), 2)
            graph.remove_edge(0, 2)
            self.assertEqual(m.edge_count(), 2)
            with self.assertRaises(ValueError):
                Mixing.from_graph(graph, ['A', 'B', None, 'A'])
            with self.assertRaises(ValueError):
                Mixing.from_graph(graph, ['A', None, 'B'])

    def test_input_and_output_are_copied(self):
        labels, edges = ['A', 'B'], [(0, 1)]
        m = Mixing(labels, edges)
        labels[0] = 'X'
        edges.clear()
        m.mixing_counts()['A']['B'] = 99
        snap = m.snapshot()
        snap['labels'][0] = 'X'
        self.assertEqual(m.mixing_counts()['A']['B'], 1)
        self.assertEqual(m.groups(), ['A', 'B'])
        with self.assertRaises(AttributeError):
            m.directed = True

    def test_csv_and_unicode(self):
        m = Mixing(['=1+1', '日本語', '  +x'], [(0, 1)])
        rows = list(csv.reader(io.StringIO(m.to_csv())))
        self.assertEqual(rows[0], ['source_group', 'target_group', 'count'])
        self.assertIn(["'=1+1", '日本語', '1'], rows)
        self.assertIn(["'  +x", '日本語', '0'], rows)

    def test_reject_invalid_inputs(self):
        for labels, edges in [(['A'], [(0, 0)]), (['A', None], [(0, 1)]), (['A', 'B'], [(0, 1), (1, 0)]), (['A'], [(True, 0)]), ([''], []), (['\ud800'], [])]:
            with self.subTest(labels=labels, edges=edges), self.assertRaises(ValueError):
                Mixing(labels, edges)
        with self.assertRaises(ValueError):
            Mixing(['A'] * 10001, [])
        with self.assertRaises(ValueError):
            Mixing([str(i) for i in range(101)], [])
        with self.assertRaises(ValueError):
            self.mix.group_external_density('A', 'A')
        with self.assertRaises(ValueError):
            self.mix.node_internal_degree(5)
        with self.assertRaises(ValueError):
            self.mix.node_external_degree(0, 'both')
        with self.assertRaises(ValueError):
            self.mix.exposure('missing')

    def test_networkx_reference(self):
        try:
            import networkx as nx
        except ImportError:
            self.skipTest('optional NetworkX reference')
        for directed in (False, True):
            labels = ['A', 'A', 'B', 'B', 'C']
            edges = [(0, 1), (0, 2), (1, 2), (2, 3), (3, 0), (4, 0)]
            m = Mixing(labels, edges, directed=directed)
            g = nx.DiGraph() if directed else nx.Graph()
            g.add_nodes_from(range(len(labels)))
            nx.set_node_attributes(g, dict(enumerate(labels)), 'group')
            g.add_edges_from(edges)
            self.assertAlmostEqual(m.nominal_assortativity(), nx.attribute_assortativity_coefficient(g, 'group'))
            self.assertAlmostEqual(m.modularity(), nx.community.modularity(g, [{0, 1}, {2, 3}, {4}]))
            reference = nx.attribute_mixing_dict(g, 'group', normalized=False)
            self.assertEqual(m.mixing_counts(), {a: {b: reference.get(a, {}).get(b, 0) for b in m.groups()} for a in m.groups()})


if __name__ == '__main__':
    unittest.main()
