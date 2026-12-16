import unittest
from tools.experiment.iterated_strategies_extended import POLICIES, decide


class ExtendedStrategiesTest(unittest.TestCase):
    def test_twenty_distinct_policies_and_determinism(self):
        self.assertEqual(len(set(POLICIES)), 20)
        for policy in POLICIES:
            with self.subTest(policy=policy):
                for own, other in (([], []), ([False], [True]), ([True, False], [False, True])):
                    value = decide(policy, own, other)
                    self.assertIs(type(value), bool)
                    self.assertEqual(value, decide(policy, own, other))

    def test_documented_transitions(self):
        self.assertEqual([decide('thue_morse', [False]*n, [False]*n) for n in range(8)], [True, False, False, True, False, True, True, False])
        self.assertTrue(decide('cooperator_hunter', [False]*4, [False]*4))
        self.assertFalse(decide('cooperator_hunter', [False]*4, [True, False, False, False]))
        self.assertEqual([decide('handshake', [False]*n, [False]*n) for n in range(3)], [False, True, True])
        self.assertTrue(decide('fortress3', [False, False], [True, False]))
        self.assertFalse(decide('fortress3', [False, False], [True, True]))
        self.assertFalse(decide('fortress4', [False]*3, [True]*3))
        self.assertTrue(decide('grumpy', [False]*11, [True]*11))

    def test_reject_invalid_input(self):
        for args in [('unknown', [], []), ('prober', [False], []), ('prober', [1], [True])]:
            with self.assertRaises(ValueError): decide(*args)
