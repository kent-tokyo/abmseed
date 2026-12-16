import math
import unittest
from tools.experiment import economic_games as g


class EconomicGamesTest(unittest.TestCase):
    def test_bilateral_games(self):
        self.assertEqual(g.dictator(10, 3), (7, 3))
        self.assertEqual(g.ultimatum(10, 3, 3), (7, 3))
        self.assertEqual(g.ultimatum(10, 3, 4), (0, 0))
        self.assertEqual(g.trust(10, 4, 3, 5), (11, 7))
        self.assertEqual(g.gift_exchange(3, 2, 4, .5), (5, 1))
        self.assertEqual(g.bilateral_trade(10, 3, 7), (3, 4))
        self.assertEqual(g.bilateral_trade(10, 3, 11), (0, 0))
        self.assertEqual(g.nash_bargaining(12, .25, -1, 1), (2, 10))

    def test_collective_games(self):
        self.assertEqual(g.public_goods([10, 8], [4, 2], 2), [12, 12])
        self.assertEqual(g.threshold_public_goods([10, 8], [4, 2], 6, 3), [9, 9])
        self.assertEqual(g.threshold_public_goods([10, 8], [4, 2], 7, 3), [6, 6])
        self.assertEqual(g.volunteer([True, False], 4, 1), [3, 4])
        self.assertEqual(g.volunteer([False, False], 4, 1), [0, 0])
        self.assertEqual(g.common_pool([3, 1], 2, 2), [3, 1])
        self.assertEqual(g.common_pool([0, 0], 2, 2), [0, 0])
        self.assertEqual(g.nonlinear_public_goods([4, 4], [2, 2], 3, .25), [5, 5])
        self.assertEqual(g.club_good([True, False, True], 10, 2), [3, 0, 3])
        self.assertEqual(g.club_good([False], 10, 2), [0])

    def test_auctions_and_allocation(self):
        values, bids = [10, 9, 8], [5, 5, 3]
        self.assertEqual(g.first_price_auction(values, bids), [5, 0, 0])
        self.assertEqual(g.second_price_auction(values, bids), [5, 0, 0])
        self.assertEqual(g.second_price_auction(values, bids, reserve=6), [0, 0, 0])
        self.assertEqual(g.second_price_auction(values, bids, reserve=4), [5, 0, 0])
        self.assertEqual(g.second_price_auction([10], [5], reserve=2), [8])
        self.assertEqual(g.all_pay_auction(values, bids), [5, -5, -3])
        self.assertEqual(g.all_pay_auction(values, bids, reserve=6), [-5, -5, -3])
        self.assertEqual(g.uniform_price_auction(values, bids, 2), [7, 6, 0])
        self.assertEqual(g.uniform_price_auction(values, bids, 3, reserve=1), [9, 8, 7])
        self.assertEqual(g.proportional_allocation([6, 6], [1, 2]), [1, 2])
        self.assertEqual(g.proportional_allocation([6, 6], [0, 0]), [0, 0])

    def test_competition(self):
        self.assertEqual(g.cournot([2, 3], 10, 1, [1, 2]), [8, 9])
        self.assertEqual(g.cournot([20], 10, 1, [2]), [-40])
        self.assertEqual(g.bertrand([3, 3, 4], [1, 2, 1], 10), [10, 5, 0])
        self.assertEqual(g.tullock_contest([1, 3], 8), [1, 3])
        self.assertEqual(g.tullock_contest([0, 0], 8), [4, 4])

    def test_invalid_input(self):
        cases = [lambda: g.dictator(1, 2), lambda: g.ultimatum(1, 2, 0),
                 lambda: g.trust(10, 4, 2, 9), lambda: g.nash_bargaining(1, 1.1),
                 lambda: g.public_goods([1], [2], 1), lambda: g.threshold_public_goods([1], [1, 2], 1, 1),
                 lambda: g.volunteer([1], 1, 1), lambda: g.club_good([], 1, 1),
                 lambda: g.common_pool([float('nan')], 1, 1), lambda: g.nonlinear_public_goods([1], [2], 1, 1),
                 lambda: g.first_price_auction([], []), lambda: g.second_price_auction([1], [1, 2]),
                 lambda: g.all_pay_auction([1], [-1]), lambda: g.uniform_price_auction([1], [1], True),
                 lambda: g.proportional_allocation([1], [float('inf')]), lambda: g.cournot([1], 1, -1, [1]),
                 lambda: g.bertrand([1], [1], -1), lambda: g.tullock_contest([1], -1),
                 lambda: g.bilateral_trade(True, 1, 1), lambda: g.gift_exchange(1, 1, 1, 10**400)]
        self.assertEqual(len(cases), 20)
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError): case()

    def test_conservation_and_permutation(self):
        for sent in range(11):
            a, b = g.trust(10, sent, 2, sent)
            self.assertEqual(a+b, 10+sent)
        a = g.public_goods([10, 20, 30], [1, 2, 3], 2)
        b = g.public_goods([30, 20, 10], [3, 2, 1], 2)
        self.assertEqual(a, list(reversed(b)))
        self.assertEqual(sum(a), 66)
        self.assertTrue(all(math.isfinite(x) for x in g.cournot([1e100, 1e100], 1e100, 1e100, [1e100, 1e100])))

    def test_randomized_conservation_and_winner_rules(self):
        import random
        rng = random.Random(129)
        for _ in range(100):
            endowments = [rng.randrange(1, 100) for _ in range(8)]
            contributions = [rng.randrange(e+1) for e in endowments]
            multiplier = rng.randrange(5)
            payoff = g.public_goods(endowments, contributions, multiplier)
            self.assertAlmostEqual(sum(payoff), sum(endowments)+(multiplier-1)*sum(contributions))
            bids = [rng.randrange(20) for _ in range(8)]
            values = [rng.randrange(20) for _ in bids]
            winner = min(i for i, bid in enumerate(bids) if bid == max(bids))
            first = g.first_price_auction(values, bids)
            second = g.second_price_auction(values, bids)
            self.assertEqual(first[winner], values[winner]-max(bids))
            self.assertEqual(second[winner], values[winner]-sorted(bids, reverse=True)[1])
            self.assertTrue(all(first[i] == second[i] == 0 for i in range(len(bids)) if i != winner))
