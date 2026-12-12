import unittest
import abmseed
from tools.experiment.decision_trace import differences


class DecisionTrace(unittest.TestCase):
    def test_trace_matches_first_divergence(self):
        record = abmseed.create_record(32, 32, 80, [30, 40], 75, 4)
        trace = list(differences(record))
        self.assertGreater(len(trace), 0)
        self.assertEqual(trace[0], abmseed.replay_record(record)["first_decision"])
        equal = abmseed.create_record(8, 8, 80, [40, 40], 1, 4)
        self.assertEqual(list(differences(equal)), [])
        record["initial_fnv1a64"] = "bad"
        with self.assertRaises(ValueError):
            list(differences(record))


if __name__ == "__main__":
    unittest.main()
