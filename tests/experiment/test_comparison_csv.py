import csv
import io
import unittest
import abmseed
from tools.experiment.comparison_csv import write_comparison


class ComparisonCSV(unittest.TestCase):
    def test_seed_and_undefined_value(self):
        comparison = abmseed.compare(8, 8, 0, [30, 40], [2**64 - 1, 0], 1)
        result = io.StringIO(newline="")
        write_comparison(comparison, result)
        rows = list(csv.DictReader(io.StringIO(result.getvalue())))
        self.assertEqual([r["seed"] for r in rows], [str(2**64 - 1), "0"])
        self.assertEqual(rows[0]["delta"], "")
        self.assertEqual(rows[0]["population"], "0")
        comparison["pairs"][0]["treatment"]["population"] = 1
        with self.assertRaises(ValueError):
            write_comparison(comparison, io.StringIO())


if __name__ == "__main__":
    unittest.main()
