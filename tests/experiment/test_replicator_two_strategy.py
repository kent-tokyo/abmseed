import csv
import io
import math
import unittest

from tools.experiment import replicator_two_strategy as r

PRISONER = [[3, 0], [5, 1]]
COEXISTENCE = [[0, 3], [1, 2]]
COORDINATION = [[3, 0], [0, 3]]
CONSTANT = [[1, 1], [0, 0]]
NEUTRAL = [[1, 2], [1, 2]]


class ReplicatorTwoStrategyTests(unittest.TestCase):
    def test_01_payoff_a(self):
        self.assertEqual(r.payoff_a(PRISONER, .5), 1.5)

    def test_02_payoff_b(self):
        self.assertEqual(r.payoff_b(PRISONER, .5), 3)

    def test_03_average_payoff(self):
        self.assertEqual(r.average_payoff(PRISONER, .5), 2.25)

    def test_04_payoff_difference(self):
        self.assertEqual(r.payoff_difference(PRISONER, .5), -1.5)

    def test_05_gradient(self):
        self.assertEqual(r.gradient(PRISONER, .5), -.375)
        self.assertEqual(r.gradient(PRISONER, 0), 0)
        self.assertEqual(r.gradient(PRISONER, 1), 0)

    def test_06_gradient_derivative(self):
        self.assertEqual(r.gradient_derivative(COEXISTENCE, .5), -.5)
        x, h = .3, 1e-6
        finite_difference = (r.gradient(PRISONER, x + h) - r.gradient(PRISONER, x - h)) / (2 * h)
        self.assertAlmostEqual(r.gradient_derivative(PRISONER, x), finite_difference, places=9)

    def test_07_mutation_flow(self):
        self.assertAlmostEqual(r.mutation_flow(.5, .2, .1), -.05)
        self.assertEqual(r.mutation_flow(0, .2, .1), .1)
        self.assertEqual(r.mutation_flow(1, .2, .1), -.2)

    def test_08_selection_mutation_gradient(self):
        self.assertAlmostEqual(r.selection_mutation_gradient(PRISONER, .5, a_to_b=.2, b_to_a=.1), -.425)

    def test_09_interior_equilibrium(self):
        self.assertEqual(r.interior_equilibrium(COEXISTENCE), .5)
        self.assertIsNone(r.interior_equilibrium(PRISONER))
        self.assertIsNone(r.interior_equilibrium(NEUTRAL))

    def test_10_equilibria(self):
        self.assertEqual(r.equilibria(COEXISTENCE), {'continuum': False, 'points': [0, .5, 1]})
        self.assertTrue(r.equilibria(NEUTRAL)['continuum'])
        self.assertEqual(r.equilibria(PRISONER)['points'], [0, 1])

    def test_11_equilibrium_stability(self):
        labels = lambda game: [v['stability'] for v in r.equilibrium_stability(game)['points']]
        self.assertEqual(labels(COEXISTENCE), ['unstable', 'stable', 'unstable'])
        self.assertEqual(labels(COORDINATION), ['stable', 'unstable', 'stable'])
        self.assertEqual(labels(PRISONER), ['stable', 'unstable'])
        self.assertEqual(labels(NEUTRAL), ['neutral', 'neutral'])
        # Zero linear derivative at the boundary requires checking the interior side.
        self.assertEqual(labels([[0, 1], [1, 1]]), ['stable', 'unstable'])
        self.assertEqual(labels([[0, 0], [0, 1]]), ['stable', 'unstable'])

    def test_12_phase_line(self):
        self.assertEqual([v['direction'] for v in r.phase_line(COEXISTENCE)], ['increase', 'decrease'])
        self.assertEqual([v['direction'] for v in r.phase_line(COORDINATION)], ['decrease', 'increase'])
        self.assertEqual(r.phase_line(NEUTRAL)[0]['direction'], 'stationary')

    def test_13_basins(self):
        self.assertEqual(r.basin(COEXISTENCE, .2), .5)
        self.assertEqual(r.basin(COEXISTENCE, .8), .5)
        self.assertEqual(r.basin(COORDINATION, .2), 0)
        self.assertEqual(r.basin(COORDINATION, .8), 1)
        self.assertEqual(r.basin(COORDINATION, .5), .5)
        self.assertEqual(r.basin(NEUTRAL, .37), .37)

    def test_14_invasion_advantages(self):
        self.assertEqual(r.invasion_advantages(PRISONER), {'A_into_B': -1, 'B_into_A': 2})

    def test_15_invasion_directions(self):
        self.assertEqual(r.invasion_directions(PRISONER), {'A_into_B': 'disadvantage', 'B_into_A': 'advantage'})
        self.assertEqual(r.invasion_directions(NEUTRAL), {'A_into_B': 'neutral', 'B_into_A': 'neutral'})

    def test_16_evolutionarily_stable_strategies(self):
        self.assertEqual(r.ess(PRISONER), {'A': False, 'B': True, 'interior': None})
        self.assertEqual(r.ess(COEXISTENCE), {'A': False, 'B': False, 'interior': .5})
        self.assertEqual(r.ess(COORDINATION), {'A': True, 'B': True, 'interior': None})
        self.assertEqual(r.ess(NEUTRAL), {'A': False, 'B': False, 'interior': None})
        self.assertTrue(r.ess([[1, 3], [1, 2]])['A'])

    def test_17_potential(self):
        self.assertEqual(r.potential(COEXISTENCE, .5), .25)
        x, h = .37, 1e-6
        derivative = (r.potential(COEXISTENCE, x + h) - r.potential(COEXISTENCE, x - h)) / (2 * h)
        self.assertAlmostEqual(derivative, r.payoff_difference(COEXISTENCE, x), places=9)

    def test_18_potential_rate(self):
        x = .2
        self.assertAlmostEqual(r.potential_rate(COEXISTENCE, x), r.payoff_difference(COEXISTENCE, x) * r.gradient(COEXISTENCE, x))
        self.assertGreaterEqual(r.potential_rate(PRISONER, x), 0)

    def test_19_euler_step(self):
        self.assertEqual(r.euler_step(CONSTANT, .5, .1), .525)
        with self.assertRaises(ValueError): r.euler_step([[100, 100], [0, 0]], .5, 1)

    def test_20_rk4_step(self):
        actual = r.rk4_step(CONSTANT, .5, .1)
        self.assertAlmostEqual(actual, r.constant_difference_solution(CONSTANT, .5, .1), places=7)
        with self.assertRaises(ValueError): r.rk4_step([[100, 100], [0, 0]], .5, 1)

    def test_21_trajectory_and_methods(self):
        rows = r.trajectory(CONSTANT, .1, .01, 500)
        self.assertEqual(len(rows), 501)
        self.assertAlmostEqual(rows[-1]['time'], 5)
        self.assertAlmostEqual(rows[-1]['frequency'], r.constant_difference_solution(CONSTANT, .1, 5), places=9)
        euler = r.trajectory(CONSTANT, .1, .01, 500, method='euler')
        self.assertLess(abs(euler[-1]['frequency'] - rows[-1]['frequency']), .002)

    def test_22_constant_difference_solution(self):
        expected = math.exp(2) / (3 + math.exp(2))
        self.assertAlmostEqual(r.constant_difference_solution(CONSTANT, .25, 2), expected)
        self.assertEqual(r.constant_difference_solution(CONSTANT, 0, 100), 0)
        self.assertEqual(r.constant_difference_solution(CONSTANT, 1, 100), 1)
        with self.assertRaises(ValueError): r.constant_difference_solution(PRISONER, .5, 1)

    def test_23_constant_difference_hitting_time(self):
        target = r.constant_difference_solution(CONSTANT, .25, 2)
        self.assertAlmostEqual(r.constant_difference_hitting_time(CONSTANT, .25, target), 2)
        self.assertIsNone(r.constant_difference_hitting_time(CONSTANT, .25, .1))
        self.assertIsNone(r.constant_difference_hitting_time(CONSTANT, .25, 1))
        self.assertEqual(r.constant_difference_hitting_time(CONSTANT, .25, .25), 0)

    def test_24_trajectory_summary(self):
        rows = r.trajectory(CONSTANT, .25, .1, 5)
        summary = r.trajectory_summary(rows)
        self.assertEqual(summary['initial'], .25)
        self.assertEqual(summary['final'], rows[-1]['frequency'])
        self.assertAlmostEqual(summary['net_change'], summary['total_variation'])

    def test_25_trajectory_csv(self):
        rows = r.trajectory(CONSTANT, .25, .1, 2)
        csv_rows = list(csv.DictReader(io.StringIO(r.trajectory_csv(rows))))
        self.assertEqual(len(csv_rows), 3)
        rows[0]['frequency'] = '=cmd'
        with self.assertRaises(ValueError): r.trajectory_csv(rows)

    def test_invalid_inputs_and_budgets(self):
        calls = [lambda: r.payoff_a([[1], [1]], .5), lambda: r.payoff_b(PRISONER, True),
                 lambda: r.gradient(PRISONER, -1), lambda: r.gradient([[float('nan'), 0], [0, 0]], .5),
                 lambda: r.mutation_flow(.5, -1, 0), lambda: r.trajectory(PRISONER, .5, 0, 1),
                 lambda: r.trajectory(PRISONER, .5, .1, 10001), lambda: r.trajectory(PRISONER, .5, .1, 1, method='bad'),
                 lambda: r.constant_difference_solution(CONSTANT, .5, -1), lambda: r.trajectory_csv([])]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_optional_scipy_ode_reference(self):
        try:
            from scipy.integrate import solve_ivp
        except ImportError:
            self.skipTest('scipy is not installed')
        result = solve_ivp(lambda t, y: [y[0] * (1 - y[0]) * (1 - 2 * y[0])], (0, 3), [.2], rtol=1e-11, atol=1e-13)
        trajectory = r.trajectory(COEXISTENCE, .2, .01, 300)
        self.assertAlmostEqual(trajectory[-1]['frequency'], float(result.y[0, -1]), places=8)


if __name__ == '__main__': unittest.main()
