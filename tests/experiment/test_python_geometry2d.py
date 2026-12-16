import math
import random
import unittest

from abmseed import geometry2d as g

SQUARE = [(0, 0), (4, 0), (4, 4), (0, 4)]


class PythonGeometry2DTests(unittest.TestCase):
    def test_01_add(self): self.assertEqual(g.add((1, 2), (3, -1)), (4, 1))
    def test_02_subtract(self): self.assertEqual(g.subtract((1, 2), (3, -1)), (-2, 3))
    def test_03_scale(self): self.assertEqual(g.scale((1, -2), -2), (-2, 4))
    def test_04_dot(self): self.assertEqual(g.dot((1, 2), (3, 4)), 11)
    def test_05_cross(self): self.assertEqual(g.cross((1, 2), (3, 4)), -2)
    def test_06_magnitude(self): self.assertEqual(g.magnitude((3, 4)), 5)

    def test_07_normalize(self):
        self.assertEqual(g.normalize((3, 4)), (.6, .8))
        self.assertEqual(g.normalize((5e-324, 0)), (1, 0))
        self.assertIsNone(g.normalize((0, 0)))
        self.assertIsNone(g.normalize((1e100, 5e-324)))

    def test_08_distance(self): self.assertEqual(g.distance((0, 0), (3, 4)), 5)
    def test_09_distance_squared(self): self.assertEqual(g.distance_squared((0, 0), (3, 4)), 25)
    def test_10_manhattan(self): self.assertEqual(g.manhattan_distance((0, 0), (3, -4)), 7)
    def test_11_chebyshev(self): self.assertEqual(g.chebyshev_distance((0, 0), (3, -4)), 4)

    def test_12_signed_angle(self):
        self.assertAlmostEqual(g.signed_angle((1, 0), (0, 1)), math.pi / 2)
        self.assertAlmostEqual(g.signed_angle((1, 0), (0, -1)), -math.pi / 2)
        self.assertEqual(g.signed_angle((1, 0), (-1, 0)), math.pi)
        self.assertIsNone(g.signed_angle((0, 0), (1, 0)))
        self.assertAlmostEqual(g.signed_angle((5e-324, 0), (0, 5e-324)), math.pi / 2)

    def test_13_angle_between(self):
        self.assertAlmostEqual(g.angle_between((1, 0), (0, -1)), math.pi / 2)
        self.assertIsNone(g.angle_between((0, 0), (1, 0)))

    def test_14_translate(self): self.assertEqual(g.translate((2, 3), (4, -1)), (6, 2))

    def test_15_rotate(self):
        x, y = g.rotate((2, 1), math.pi / 2, origin=(1, 1))
        self.assertAlmostEqual(x, 1)
        self.assertAlmostEqual(y, 2)
        self.assertEqual(g.rotate((2, 1), 0, origin=(1, 1)), (2, 1))

    def test_16_interpolate(self):
        self.assertEqual(g.interpolate((0, 0), (4, 8), .25), (1, 2))
        self.assertEqual(g.interpolate((0, 0), (4, 8), 1), (4, 8))

    def test_17_orientation(self):
        self.assertEqual(g.orientation((0, 0), (1, 0), (0, 1)), 1)
        self.assertEqual(g.orientation((0, 0), (0, 1), (1, 0)), -1)
        self.assertEqual(g.orientation((0, 0), (1, 1), (2, 2)), 0)
        self.assertEqual(g.orientation((0, 0), (5e-324, 0), (0, 5e-324)), 1)
        self.assertIsNone(g.cross((5e-324, 0), (0, 5e-324)))

    def test_18_project_to_segment(self):
        self.assertEqual(g.project_to_segment((2, 3), (0, 0), (4, 0)), (2, 0))
        self.assertEqual(g.project_to_segment((9, 3), (0, 0), (4, 0)), (4, 0))
        self.assertEqual(g.project_to_segment((9, 3), (1, 2), (1, 2)), (1, 2))

    def test_19_point_segment_distance(self):
        self.assertEqual(g.point_segment_distance((2, 3), (0, 0), (4, 0)), 3)
        self.assertEqual(g.point_segment_distance((3, 4), (0, 0), (0, 0)), 5)

    def test_20_segment_intersection(self):
        crossing = g.segment_intersection((0, 0), (4, 4), (0, 4), (4, 0))
        self.assertEqual(crossing, {'kind': 'point', 'point': (2, 2), 'overlap': None})
        overlap = g.segment_intersection((0, 0), (4, 0), (3, 0), (1, 0))
        self.assertEqual(overlap, {'kind': 'overlap', 'point': None, 'overlap': [(1, 0), (3, 0)]})
        self.assertEqual(g.segment_intersection((0, 0), (1, 0), (2, 0), (3, 0))['kind'], 'none')
        self.assertEqual(g.segment_intersection((1, 0), (1, 0), (0, 0), (2, 0))['point'], (1, 0))
        self.assertEqual(g.segment_intersection((0, 0), (1, 1), (1, 1), (2, 0))['point'], (1, 1))

    def test_21_segments_intersect(self):
        self.assertTrue(g.segments_intersect((0, 0), (4, 4), (0, 4), (4, 0)))
        self.assertFalse(g.segments_intersect((0, 0), (1, 0), (0, 1), (1, 1)))
        self.assertFalse(g.segments_intersect((0, 0), (0, 0), (1, 1), (1, 1)))

    def test_22_polyline_length(self): self.assertEqual(g.polyline_length([(0, 0), (3, 4), (6, 4)]), 8)
    def test_23_polygon_perimeter(self): self.assertEqual(g.polygon_perimeter(SQUARE), 16)
    def test_24_polygon_signed_area(self):
        self.assertEqual(g.polygon_signed_area(SQUARE), 16)
        self.assertEqual(g.polygon_signed_area(list(reversed(SQUARE))), -16)
    def test_25_polygon_area(self): self.assertEqual(g.polygon_area(list(reversed(SQUARE))), 16)
    def test_26_polygon_centroid(self):
        self.assertEqual(g.polygon_centroid(SQUARE), (2, 2))
        self.assertEqual(g.polygon_centroid(list(reversed(SQUARE))), (2, 2))
        self.assertIsNone(g.polygon_centroid([(0, 0), (1, 1), (2, 2)]))

    def test_27_point_in_polygon(self):
        self.assertEqual(g.point_in_polygon((2, 2), SQUARE), 'inside')
        self.assertEqual(g.point_in_polygon((4, 2), SQUARE), 'boundary')
        self.assertEqual(g.point_in_polygon((0, 0), SQUARE), 'boundary')
        self.assertEqual(g.point_in_polygon((5, 2), SQUARE), 'outside')
        concave = [(0, 0), (3, 0), (3, 1), (1, 1), (1, 3), (0, 3)]
        self.assertEqual(g.point_in_polygon((2, 2), concave), 'outside')

    def test_28_bounding_box(self): self.assertEqual(g.bounding_box([(1, 2), (-1, 3), (5, -2)]), (-1, -2, 5, 3))
    def test_29_box_contains(self):
        self.assertTrue(g.box_contains((0, 0, 4, 4), (4, 2)))
        self.assertFalse(g.box_contains((0, 0, 4, 4), (5, 2)))
    def test_30_box_intersection(self):
        self.assertEqual(g.box_intersection((0, 0, 2, 2), (2, 1, 4, 3)), (2, 1, 2, 2))
        self.assertIsNone(g.box_intersection((0, 0, 1, 1), (2, 2, 3, 3)))
    def test_31_boxes_intersect(self):
        self.assertTrue(g.boxes_intersect((0, 0, 1, 1), (1, 1, 2, 2)))
        self.assertFalse(g.boxes_intersect((0, 0, 1, 1), (2, 2, 3, 3)))

    def test_large_offset_area_and_centroid(self):
        base = 10**16
        square = [(base, base), (base + 4, base), (base + 4, base + 4), (base, base + 4)]
        self.assertEqual(g.polygon_area(square), 16)
        self.assertEqual(g.polygon_centroid(square), (float(base + 2), float(base + 2)))
        self.assertEqual(g.point_in_polygon((base + 2, base + 2), square), 'inside')

    def test_unrepresentable_intersection_coordinate(self):
        a, b = (0, 0), (5e-324, 0)
        c, d = (0, -5e-324), (5e-324, 5e-324)
        self.assertTrue(g.segments_intersect(a, b, c, d))
        with self.assertRaises(ValueError): g.segment_intersection(a, b, c, d)

    def test_invalid_inputs_and_limits(self):
        calls = [lambda: g.add((True, 0), (1, 1)), lambda: g.distance((float('nan'), 0), (0, 0)),
                 lambda: g.orientation((1e101, 0), (0, 0), (1, 1)), lambda: g.interpolate((0, 0), (1, 1), 1.1),
                 lambda: g.rotate((0, 0), 1e7), lambda: g.polyline_length([(0, 0)]),
                 lambda: g.polygon_area([(0, 0), (1, 1)]), lambda: g.bounding_box([(0, 0)] * 10001),
                 lambda: g.box_contains((1, 1, 0, 0), (0, 0)), lambda: g.normalize((float('inf'), 0))]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_segment_symmetry_on_seeded_cases(self):
        rng = random.Random(321)
        for _ in range(250):
            points = [tuple(rng.randrange(-5, 6) for _ in range(2)) for _ in range(4)]
            a, b, c, d = points
            expected = g.segment_intersection(a, b, c, d)
            self.assertEqual(expected, g.segment_intersection(c, d, a, b))
            self.assertEqual(expected, g.segment_intersection(b, a, d, c))
            self.assertEqual(expected['kind'] != 'none', g.segments_intersect(a, b, c, d))

    def test_orientation_translation_invariance(self):
        rng = random.Random(324)
        for _ in range(100):
            points = [tuple(rng.randrange(-100, 101) for _ in range(2)) for _ in range(3)]
            moved = [(x + 12345, y - 6789) for x, y in points]
            self.assertEqual(g.orientation(*points), g.orientation(*moved))

    def test_optional_scipy_convex_hulls(self):
        try:
            from scipy.spatial import ConvexHull
        except ImportError:
            self.skipTest('scipy is not installed')
        rng = random.Random(71)
        for _ in range(20):
            points = [(rng.uniform(-10, 10), rng.uniform(-10, 10)) for _ in range(20)]
            hull = ConvexHull(points)
            polygon = [points[i] for i in hull.vertices]
            self.assertAlmostEqual(g.polygon_area(polygon), float(hull.volume), places=10)
            self.assertAlmostEqual(g.polygon_perimeter(polygon), float(hull.area), places=10)


if __name__ == '__main__': unittest.main()
