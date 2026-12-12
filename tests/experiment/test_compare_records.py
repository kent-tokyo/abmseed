import unittest
import abmseed
from tools.experiment.compare_records import compare


class CompareRecords(unittest.TestCase):
    def test_compare_and_reject_mismatch(self):
        seeds = [2**64 - 1, 1, 1]
        records = [abmseed.create_record(8, 8, 80, [30, 40], s, 3) for s in seeds]
        self.assertEqual(compare(records), abmseed.compare(8, 8, 80, [30, 40], seeds, 3))
        invalid = [*records]
        invalid[1] = dict(invalid[1], steps=4)
        with self.assertRaisesRegex(ValueError, "line 2"):
            compare(invalid)
        invalid[1] = dict(records[1], initial_fnv1a64="bad")
        with self.assertRaisesRegex(ValueError, "line 2"):
            compare(invalid)
        with self.assertRaises(ValueError):
            compare([])


if __name__ == "__main__":
    unittest.main()
