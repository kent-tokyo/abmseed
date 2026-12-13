import unittest
from tools.experiment import network_game, network_snapshot


class NetworkGameTest(unittest.TestCase):
    def test_payoffs_and_isolate(self):
        graph = network_snapshot.create(False, 4, [], [[0, 1], [1, 2]])
        data = network_game.run(graph, {0: 0, 1: 1, 2: 0, 3: 1}, [[3, 0], [5, 1]], 2, 7)
        self.assertEqual(data[0]['payoffs'], {0: 0, 1: 10, 2: 0, 3: 0})
        self.assertEqual(data[-1]['strategies'][3], 1)
        self.assertEqual(data, network_game.run(graph, {0: 0, 1: 1, 2: 0, 3: 1}, [[3, 0], [5, 1]], 2, 7))

    def test_mutation_and_removed_ids(self):
        graph = network_snapshot.create(False, 3, [1], [])
        data = network_game.run(graph, {0: 0, 2: 1}, [[0, 0], [0, 0]], 1, 1, mutation=1)
        self.assertEqual(data[1]['strategies'], {0: 1, 2: 0})
        with self.assertRaises(ValueError):
            network_game.run(graph, {0: 0}, [[0, 0], [0, 0]], 1, 1)

    def test_rejects_directed_and_invalid(self):
        graph = network_snapshot.create(True, 2, [], [[0, 1]])
        with self.assertRaises(ValueError):
            network_game.run(graph, {0: 0, 1: 1}, [[0, 0], [0, 0]], 1, 1)
        graph = network_snapshot.create(False, 1, [], [])
        with self.assertRaises(ValueError):
            network_game.run(graph, {0: 0}, [[0, 0], [0, float('nan')]], 1, 1)
