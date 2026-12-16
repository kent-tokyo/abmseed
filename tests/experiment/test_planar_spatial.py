from fractions import Fraction
import math
import random
import unittest

from tools.experiment import network_snapshot as ns
from tools.experiment import planar_spatial as p

POINTS = [[0, 0], [3, 0], [0, 4]]


def edge_set(graph): return {tuple(x) for x in ns.inspect(graph)['edges']}


class PlanarSpatialTests(unittest.TestCase):
    def test_01_bounds(self):
        self.assertEqual(p.bounds(POINTS), [0, 0, 3, 4])

    def test_02_centroid(self):
        self.assertEqual(p.centroid(POINTS), [1, 4 / 3])

    def test_03_weighted_centroid(self):
        self.assertEqual(p.weighted_centroid(POINTS, [1, 2, 1]), [1.5, 1])
        self.assertEqual(p.weighted_centroid(POINTS, [0, 0, 1e100]), [0, 4])

    def test_04_pairwise_distances(self):
        self.assertEqual(p.pairwise_distances(POINTS), [{'a': 0, 'b': 1, 'distance': 3}, {'a': 0, 'b': 2, 'distance': 4}, {'a': 1, 'b': 2, 'distance': 5}])

    def test_05_distance_matrix(self):
        self.assertEqual(p.distance_matrix(POINTS), [[0, 3, 4], [3, 0, 5], [4, 5, 0]])

    def test_06_nearest_neighbors_and_ties(self):
        self.assertEqual(p.nearest_neighbors(POINTS), [{'point': 0, 'neighbor': 1, 'distance': 3}, {'point': 1, 'neighbor': 0, 'distance': 3}, {'point': 2, 'neighbor': 0, 'distance': 4}])
        self.assertEqual(p.nearest_neighbors([[0, 0], [0, 0], [0, 0]])[2]['neighbor'], 0)
        self.assertIsNone(p.nearest_neighbors([[0, 0]])[0]['neighbor'])

    def test_07_radius_pairs_includes_boundary(self):
        self.assertEqual([(r['a'], r['b']) for r in p.radius_pairs(POINTS, 4)], [(0, 1), (0, 2)])
        self.assertEqual(len(p.radius_pairs([[0, 0], [0, 0]], 0)), 1)

    def test_08_mean_nearest(self):
        self.assertAlmostEqual(p.mean_nearest_distance(POINTS), 10 / 3)
        self.assertIsNone(p.mean_nearest_distance([[0, 0]]))

    def test_09_mean_pair(self):
        self.assertEqual(p.mean_pair_distance(POINTS), 4)
        self.assertIsNone(p.mean_pair_distance([[0, 0]]))

    def test_10_min_pair(self):
        self.assertEqual(p.min_pair_distance(POINTS), 3)
        self.assertIsNone(p.min_pair_distance([[0, 0]]))

    def test_11_max_pair(self):
        self.assertEqual(p.max_pair_distance(POINTS), 5)
        self.assertIsNone(p.max_pair_distance([[0, 0]]))

    def test_12_bounding_box_area(self):
        self.assertEqual(p.bounding_box_area(POINTS), 12)
        self.assertEqual(p.bounding_box_area([[0, 0]]), 0)
        with self.assertRaises(ValueError): p.bounding_box_area([[0, 0], [1e-200, 1e-200]])

    def test_13_radius_graph(self):
        graph = p.radius_graph(POINTS, 4)
        self.assertEqual(edge_set(graph), {(0, 1), (0, 2)})
        self.assertFalse(ns.inspect(graph)['directed'])
        self.assertEqual(ns.shortest_path(graph, 1, 2), [1, 0, 2])

    def test_14_knn_union_and_mutual(self):
        points = [[0, 0], [1, 0], [4, 0], [10, 0]]
        self.assertEqual(edge_set(p.knn_graph(points, 1, mode='union')), {(0, 1), (1, 2), (2, 3)})
        self.assertEqual(edge_set(p.knn_graph(points, 1, mode='mutual')), {(0, 1)})
        self.assertEqual(edge_set(p.knn_graph([[0, 0], [0, 0], [0, 0]], 1)), {(0, 1), (0, 2)})

    def test_15_quadrat_counts_upper_boundary(self):
        pts = [[0, 0], [1, 0], [2, 2], [1, 1]]
        self.assertEqual(p.quadrat_counts(pts, [0, 0, 2, 2], 2, 2), [[1, 1], [0, 2]])

    def test_16_quadrat_density(self):
        self.assertEqual(p.quadrat_density([[0, 0], [2, 2]], [0, 0, 2, 2], 2, 2), [[1, 0], [0, 1]])

    def test_17_quadrat_dispersion(self):
        self.assertEqual(p.quadrat_dispersion([[0, 0], [2, 2]], [0, 0, 2, 2], 2, 2), .5)

    def test_18_g_function(self):
        self.assertAlmostEqual(p.g_function(POINTS, 3), 2 / 3)
        self.assertIsNone(p.g_function([[0, 0]], 3))

    def test_19_f_function(self):
        self.assertEqual(p.f_function([[0, 0]], [[0, 0], [1, 0], [3, 0]], 1), 2 / 3)

    def test_20_ripley_k(self):
        self.assertEqual(p.ripley_k(POINTS, [0, 0, 3, 4], 4), 8)
        self.assertIsNone(p.ripley_k([[0, 0]], [0, 0, 1, 1], 1))

    def test_21_ripley_l(self):
        self.assertAlmostEqual(p.ripley_l(POINTS, [0, 0, 3, 4], 4), math.sqrt(8 / math.pi))

    def test_22_distance_histogram(self):
        self.assertEqual(p.distance_histogram(POINTS, [3, 4, 5]), {'edges': [3, 4, 5], 'counts': [1, 2], 'underflow': 0, 'overflow': 0})
        self.assertEqual(p.distance_histogram(POINTS, [3.5, 4.5])['underflow'], 1)
        self.assertEqual(p.distance_histogram(POINTS, [3.5, 4.5])['overflow'], 1)

    def test_23_morans_i(self):
        graph = ns.create(False, 3, [], [[0, 1], [1, 2]])
        self.assertAlmostEqual(p.morans_i(graph, [1, 2, 4]), -1 / 28)
        self.assertAlmostEqual(p.morans_i(graph, [1e16, 1e16 + 2, 1e16 + 6]), -1 / 28)
        self.assertIsNone(p.morans_i(graph, [2, 2, 2]))

    def test_24_gearys_c(self):
        graph = ns.create(False, 3, [], [[0, 1], [1, 2]])
        self.assertAlmostEqual(p.gearys_c(graph, [1, 2, 4]), 15 / 28)
        self.assertAlmostEqual(p.gearys_c(graph, [1e16, 1e16 + 2, 1e16 + 6]), 15 / 28)
        self.assertIsNone(p.gearys_c(graph, [2, 2, 2]))

    def test_row_standardization_against_rational_reference(self):
        graph = ns.create(False, 4, [], [[0, 1], [0, 2], [0, 3]])
        values = [1, 2, 5, 10]
        mean = Fraction(sum(values), 4)
        z = [v - mean for v in values]
        den = sum(v * v for v in z)
        weights = [(0, j, Fraction(1, 3)) for j in (1, 2, 3)] + [(j, 0, Fraction(1)) for j in (1, 2, 3)]
        s0 = sum(w for _, _, w in weights)
        expected_i = 4 * sum(w * z[i] * z[j] for i, j, w in weights) / s0 / den
        expected_c = 3 * sum(w * (values[i] - values[j]) ** 2 for i, j, w in weights) / (2 * s0 * den)
        self.assertAlmostEqual(p.morans_i(graph, values, row_standardized=True), float(expected_i))
        self.assertAlmostEqual(p.gearys_c(graph, values, row_standardized=True), float(expected_c))

    def test_removed_nodes_and_isolates(self):
        graph = ns.create(False, 5, [1], [[0, 2], [2, 3]])
        self.assertTrue(math.isfinite(p.morans_i(graph, [1, None, 2, 4, 8])))
        self.assertTrue(math.isfinite(p.gearys_c(graph, [1, None, 2, 4, 8], row_standardized=True)))
        with self.assertRaises(ValueError): p.morans_i(graph, [1, 0, 2, 4, 8])
        empty = ns.create(False, 3, [], [])
        self.assertIsNone(p.morans_i(empty, [1, 2, 4]))
        self.assertIsNone(p.gearys_c(empty, [1, 2, 4]))

    def test_invalid_inputs_and_budgets(self):
        directed = ns.create(True, 2, [], [[0, 1]])
        calls = [lambda: p.bounds([]), lambda: p.bounds([[True, 0]]), lambda: p.centroid([[float('inf'), 0]]),
                 lambda: p.centroid([[2**53 + 1, 0]]), lambda: p.bounds([[0, 0]] * 1001),
                 lambda: p.weighted_centroid(POINTS, [0, 0, 0]), lambda: p.radius_pairs(POINTS, -1),
                 lambda: p.knn_graph(POINTS, 0), lambda: p.knn_graph(POINTS, 1, mode='bad'),
                 lambda: p.quadrat_counts(POINTS, [0, 0, 1, 1], 1, 1), lambda: p.quadrat_counts(POINTS, [0, 0, 3, 4], 0, 1),
                 lambda: p.ripley_k(POINTS, [0, 0, 0, 4], 1), lambda: p.distance_histogram(POINTS, [1, 1]),
                 lambda: p.morans_i(directed, [0, 1]), lambda: p.gearys_c(directed, [0, 1]),
                 lambda: p.radius_graph([[0, 0]] * 450, 0)]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_optional_scipy_distance_reference(self):
        try:
            from scipy.spatial.distance import cdist
        except ImportError:
            self.skipTest('scipy is not installed')
        rng = random.Random(42)
        points = [[rng.uniform(-100, 100), rng.uniform(-100, 100)] for _ in range(25)]
        expected = cdist(points, points)
        actual = p.distance_matrix(points)
        for i in range(len(points)):
            for j in range(len(points)):
                self.assertAlmostEqual(actual[i][j], float(expected[i, j]), places=11)


if __name__ == '__main__': unittest.main()
