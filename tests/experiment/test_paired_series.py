import csv
import io
import unittest
import abmseed
from tools.experiment.paired_series import write_series


class PairedSeries(unittest.TestCase):
    def test_sampling_final_step_and_zero(self):
        record = abmseed.create_record(8, 8, 80, [30, 40], 1, 5)
        out = io.StringIO(newline="")
        write_series(record, 2, out)
        rows = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual([r["tick"] for r in rows], ["2", "4", "5"])
        result = abmseed.replay_record(record)
        self.assertEqual(float(rows[-1]["baseline_share"]), result["baseline"]["same_neighbor_share"])
        self.assertEqual(int(rows[-1]["treatment_moves"]), result["treatment"]["moves"])
        with self.assertRaises(ValueError):
            write_series(record, 0, io.StringIO())
        zero = abmseed.create_record(8, 8, 80, [30, 40], 1, 0)
        out = io.StringIO()
        write_series(zero, 1, out)
        self.assertEqual(len(out.getvalue().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
