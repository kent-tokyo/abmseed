import itertools
import math
import unittest

from abmseed import design as d


class PythonParameterDesignTests(unittest.TestCase):
    def test_01_linear_axis(self):
        self.assertEqual(d.linear_axis(0, 1, 5), [0, .25, .5, .75, 1])
        self.assertEqual(d.linear_axis(2, -2, 3), [2, 0, -2])
        self.assertEqual(d.linear_axis(3, 9, 1), [3])

    def test_02_geometric_axis(self):
        values = d.geometric_axis(1, 100, 3)
        self.assertEqual((values[0], values[-1]), (1, 100))
        self.assertAlmostEqual(values[1], 10)

    def test_03_log_axis(self):
        self.assertEqual(d.log_axis(-2, 2, 3), [.01, 1, 100])
        self.assertEqual(d.log_axis(0, 3, 4, base=2), [1, 2, 4, 8])

    def test_04_integer_axis(self):
        self.assertEqual(d.integer_axis(1, 6, 2), [1, 3, 5])
        self.assertEqual(d.integer_axis(4, -1, -2), [4, 2, 0])
        self.assertEqual(d.integer_axis(3, 3, -1), [3])

    def test_05_categorical_axis(self):
        self.assertEqual(d.categorical_axis(['a', 'b', None, False, 0]), ['a', 'b', None, False, 0])
        with self.assertRaises(ValueError): d.categorical_axis(['a', 'a'])

    def test_06_cartesian_grid(self):
        self.assertEqual(d.cartesian_grid({'x': [1, 2], 'y': ['a', 'b']}),
                         [{'x': 1, 'y': 'a'}, {'x': 1, 'y': 'b'}, {'x': 2, 'y': 'a'}, {'x': 2, 'y': 'b'}])

    def test_07_zipped_design(self):
        self.assertEqual(d.zipped_design({'x': [1, 2], 'y': ['a', 'b']}), [{'x': 1, 'y': 'a'}, {'x': 2, 'y': 'b'}])
        with self.assertRaises(ValueError): d.zipped_design({'x': [1], 'y': [2, 3]})

    def test_08_one_at_a_time(self):
        result = d.one_at_a_time({'x': [1, 2, 3], 'y': ['a', 'b']}, {'x': 2, 'y': 'a'})
        self.assertEqual(result, [{'x': 2, 'y': 'a'}, {'x': 1, 'y': 'a'}, {'x': 3, 'y': 'a'}, {'x': 2, 'y': 'b'}])
        with self.assertRaises(ValueError): d.one_at_a_time({'x': [1]}, {'x': 1.0})

    def test_09_two_level_factorial(self):
        result = d.two_level_factorial({'x': [0, 1], 'y': [-1, 1]})
        self.assertEqual({(r['x'], r['y']) for r in result}, set(itertools.product([0, 1], [-1, 1])))

    def test_10_center_point(self):
        self.assertEqual(d.center_point({'x': [2, 6], 'y': [-1, 1]}), {'x': 4, 'y': 0})
        with self.assertRaises(ValueError): d.center_point({'x': [1e16, 1e16 + 2]})

    def test_11_axial_points(self):
        result = d.axial_points({'x': [0, 2], 'y': [0, 4]})
        self.assertEqual(result, [{'x': 0, 'y': 2}, {'x': 2, 'y': 2}, {'x': 1, 'y': 0}, {'x': 1, 'y': 4}])

    def test_12_face_centered_composite(self):
        result = d.face_centered_composite({'x': [0, 2], 'y': [0, 4]})
        self.assertEqual(len(result), 9)
        self.assertEqual(result[-1], {'x': 1, 'y': 2})
        self.assertEqual(len({(r['x'], r['y']) for r in result}), 9)

    def test_13_box_behnken(self):
        result = d.box_behnken({'x': [-1, 1], 'y': [-1, 1], 'z': [-1, 1]})
        self.assertEqual(len(result), 13)
        self.assertTrue(all(sum(v == 0 for v in row.values()) == 1 for row in result[:-1]))
        self.assertEqual(result[-1], {'x': 0, 'y': 0, 'z': 0})

    def test_14_simplex_lattice(self):
        result = d.simplex_lattice(3, 2)
        self.assertEqual(len(result), 6)
        self.assertEqual(len(set(result)), 6)
        self.assertTrue(all(abs(sum(row) - 1) < 1e-15 for row in result))
        self.assertIn((0, .5, .5), result)

    def test_15_uniform_design(self):
        bounds = {'x': [-2, 4], 'y': [10, 11]}
        result = d.uniform_design(bounds, 30, 42)
        self.assertEqual(result, d.uniform_design(bounds, 30, '42'))
        self.assertTrue(all(-2 <= x['x'] <= 4 and 10 <= x['y'] <= 11 for x in result))

    def test_16_log_uniform_design(self):
        result = d.log_uniform_design({'x': [.001, 1000]}, 30, 1)
        self.assertTrue(all(.001 <= row['x'] <= 1000 for row in result))
        self.assertEqual(result, d.log_uniform_design({'x': [.001, 1000]}, 30, 1))

    def test_17_integer_random_design(self):
        result = d.integer_random_design({'x': [-2, 2], 'y': [8, 8]}, 40, 3)
        self.assertTrue(all(type(row['x']) is int and -2 <= row['x'] <= 2 and row['y'] == 8 for row in result))
        self.assertEqual(result, d.integer_random_design({'x': [-2, 2], 'y': [8, 8]}, 40, 3))

    def test_18_categorical_random_design(self):
        result = d.categorical_random_design({'x': ['a', 'b'], 'flag': [True, False]}, 30, 9)
        self.assertTrue(all(r['x'] in ('a', 'b') and type(r['flag']) is bool for r in result))
        self.assertEqual(result, d.categorical_random_design({'x': ['a', 'b'], 'flag': [True, False]}, 30, 9))

    def test_19_latin_hypercube(self):
        result = d.latin_hypercube({'x': [0, 1], 'y': [10, 20]}, 20, 10)
        self.assertEqual(result, d.latin_hypercube({'x': [0, 1], 'y': [10, 20]}, 20, 10))
        self.assertEqual({min(19, int(row['x'] * 20)) for row in result}, set(range(20)))
        self.assertEqual({min(19, int((row['y'] - 10) / 10 * 20)) for row in result}, set(range(20)))
        with self.assertRaises(ValueError): d.latin_hypercube({'x': [1e16, 1e16 + 2]}, 20, 1)

    def test_20_antithetic_uniform(self):
        result = d.antithetic_uniform({'x': [-2, 4], 'y': [10, 20]}, 10, 8)
        self.assertEqual(len(result), 20)
        for a, b in zip(result[::2], result[1::2]):
            self.assertAlmostEqual(a['x'] + b['x'], 2)
            self.assertAlmostEqual(a['y'] + b['y'], 30)

    def test_21_holdout_indices(self):
        result = d.holdout_indices(10, 3, 5)
        self.assertEqual(result, d.holdout_indices(10, 3, 5))
        self.assertEqual(len(result['validation']), 3)
        self.assertFalse(set(result['train']) & set(result['validation']))
        self.assertEqual(set(result['train']) | set(result['validation']), set(range(10)))

    def test_22_kfold_indices(self):
        result = d.kfold_indices(11, 3, 5)
        self.assertEqual(result, d.kfold_indices(11, 3, 5))
        self.assertEqual([len(row['validation']) for row in result], [4, 4, 3])
        self.assertEqual(sorted(i for row in result for i in row['validation']), list(range(11)))
        for row in result:
            self.assertFalse(set(row['train']) & set(row['validation']))
            self.assertEqual(set(row['train']) | set(row['validation']), set(range(11)))

    def test_23_with_seeds(self):
        rows = [{'x': 1}, {'x': 2}]
        result = d.with_seeds(rows, [1, str(2**64 - 1)])
        self.assertEqual([item['seed'] for item in result], ['1', str(2**64 - 1), '1', str(2**64 - 1)])
        result[0]['parameters']['x'] = 99
        self.assertEqual(rows[0]['x'], 1)
        with self.assertRaises(ValueError): d.with_seeds(rows, [1, '1'])

    def test_limits_and_invalid_inputs(self):
        calls = [lambda: d.linear_axis(0, 1, 0), lambda: d.linear_axis(True, 1, 2),
                 lambda: d.geometric_axis(0, 1, 2), lambda: d.log_axis(0, 1000, 2),
                 lambda: d.integer_axis(1, 5, -1), lambda: d.categorical_axis([float('nan')]),
                 lambda: d.cartesian_grid({'=x': [1]}), lambda: d.cartesian_grid({'x': list(range(101)), 'y': list(range(100))}),
                 lambda: d.one_at_a_time({'x': [1]}, {'y': 1}), lambda: d.two_level_factorial({'x': [1, 1]}),
                 lambda: d.face_centered_composite({'x': [0, 1]}), lambda: d.box_behnken({'x': [0, 1], 'y': [0, 1]}),
                 lambda: d.simplex_lattice(10, 100), lambda: d.uniform_design({'x': [0, 1]}, 1, '01'),
                 lambda: d.log_uniform_design({'x': [0, 1]}, 1, 0), lambda: d.integer_random_design({'x': [3, 1]}, 1, 0),
                 lambda: d.holdout_indices(3, 3, 0), lambda: d.kfold_indices(3, 4, 0),
                 lambda: d.with_seeds([{'x': []}], [1]), lambda: d.antithetic_uniform({'x': [0, 1]}, 5001, 0)]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_seed_reproducibility_and_range(self):
        for seed in [0, 1, 2**64 - 1]:
            self.assertEqual(d.latin_hypercube({'x': [0, 1]}, 5, seed), d.latin_hypercube({'x': [0, 1]}, 5, str(seed)))
        for seed in [-1, 2**64, True, '01']:
            with self.subTest(seed=seed), self.assertRaises(ValueError): d.uniform_design({'x': [0, 1]}, 1, seed)


if __name__ == '__main__': unittest.main()
