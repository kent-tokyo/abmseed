import unittest
from tools.experiment.normal_form import Game


class NormalFormTest(unittest.TestCase):
    def test_prisoners_dilemma(self):
        g = Game([[3, 0], [5, 1]], [[3, 5], [0, 1]])
        self.assertEqual(g.nash(), [(1, 1)])
        self.assertEqual(g.dominated_actions(0), [0])
        self.assertEqual(g.dominated_actions(1), [0])
        self.assertEqual(g.pareto_frontier(), [(0, 0), (0, 1), (1, 0)])
        self.assertEqual(g.welfare_maxima(), [(0, 0)])
        self.assertEqual(g.regret(0, 0), (2, 2))
        self.assertEqual(g.max_regret(0, 0), 2)
        self.assertIn((0, 0), g.epsilon_nash(2))
        self.assertEqual(g.maximin(0), (1, [1]))
        self.assertEqual(g.minimax(0), (1, [1]))
        self.assertTrue(g.symmetric())
        self.assertFalse(g.zero_sum())
        self.assertFalse(g.constant_sum())
        self.assertEqual(g.coordination_outcomes(), [(0, 0), (1, 1)])
        self.assertEqual(g.payoff(0, 1), (0, 5))
        self.assertEqual(g.expected_payoff([.5, .5], [.5, .5]), (2.25, 2.25))
        self.assertEqual(g.transpose().payoff(1, 0), (5, 0))

    def test_zero_sum_and_weak_dominance(self):
        g = Game([[1, -1], [-1, 1]], [[-1, 1], [1, -1]])
        self.assertTrue(g.zero_sum())
        self.assertTrue(g.constant_sum())
        self.assertEqual(g.nash(), [])
        self.assertEqual(g.maximin(0), (-1, [0, 1]))
        self.assertEqual(g.minimax(0), (1, [0, 1]))
        h = Game([[1, 2], [1, 3]], [[0, 0], [0, 0]])
        self.assertEqual(h.dominated(0, 0), [])
        self.assertEqual(h.dominated(0, 0, strict=False), [1])
        self.assertEqual(h.best_responses(0, 0), [0, 1])

    def test_rectangular_transpose_and_validation(self):
        g = Game([[1, 2, 3], [4, 5, 6]], [[-1, -2, -3], [-4, -5, -6]])
        self.assertEqual(g.transpose().transpose().row, g.row)
        self.assertEqual(g.transpose().transpose().column, g.column)
        self.assertEqual(g.action_payoffs(1, 2), [-3, -6])
        with self.assertRaises(ValueError): g.coordination_outcomes()
        with self.assertRaises(ValueError): g.expected_payoff([1, 0], [0, 0, 0])
        with self.assertRaises(ValueError): g.payoff(-1, 0)
        with self.assertRaises(ValueError): Game([[float('nan')]], [[0]])
        with self.assertRaises(ValueError): g.epsilon_nash(-1)
