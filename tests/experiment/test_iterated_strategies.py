import unittest
from tools.experiment.iterated_strategies import STRATEGIES, decide


class StrategiesTest(unittest.TestCase):
    def test_each_strategy_has_a_known_transition(self):
        cases = {
            'anti_tit_for_tat': ([False], [False], True),
            'appeaser': ([True], [True], False),
            'bully': ([], [], True),
            'aggravater': ([True] * 3, [False] * 3, False),
            'doubler': ([False], [True], True),
            'fool_me_once': ([False] * 2, [True, True], True),
            'forgiver': ([False] * 10, [True] + [False] * 9, False),
            'forgiving_tit_for_tat': ([False] * 2, [True, False], False),
            'grudger_alternator': ([True], [True], False),
            'hard_tit_for_tat': ([False] * 3, [True, False, False], True),
            'hard_tit_for_two_tats': ([False] * 3, [True, True, False], True),
            'opposite_grudger': ([True], [False], False),
            'sneaky_tit_for_tat': ([False] * 2, [False] * 2, True),
            'spiteful_tit_for_tat': ([False] * 3, [True, True, False], True),
            'majority': ([False] * 2, [True, False], False),
            'hard_majority': ([False] * 2, [True, False], True),
            'alternator': ([False], [False], True),
            'cycler_ccd': ([False] * 2, [False] * 2, True),
            'cycler_ddc': ([False] * 2, [False] * 2, False),
            'cycler_cccd': ([False] * 3, [False] * 3, True),
        }
        self.assertEqual(set(cases), set(STRATEGIES))
        for name, (own, other, expected) in cases.items():
            with self.subTest(name=name):
                self.assertIs(decide(name, own, other), expected)

    def test_reject_invalid_histories(self):
        with self.assertRaises(ValueError): decide('missing', [], [])
        with self.assertRaises(ValueError): decide('bully', [False], [])
        with self.assertRaises(ValueError): decide('bully', [1], [True])
