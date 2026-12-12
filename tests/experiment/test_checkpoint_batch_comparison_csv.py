import csv
import io
import unittest
from tools.experiment import checkpoint_batch as batch
from tools.experiment.checkpoint_batch_comparison_csv import write


class ComparisonCSV(unittest.TestCase):
    def test_order_and_mismatch(self):
        a = batch.create(8, 8, 80, 30, [2**64-1, 1, 1])
        b = batch.fork(a, 70)
        out = io.StringIO(newline='')
        write(a, b, out)
        rows = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual([r['seed'] for r in rows], [str(2**64-1), '1', '1'])
        self.assertTrue(all(r['agents_moved'] == '0' for r in rows))
        out = io.StringIO(newline='')
        with self.assertRaises(ValueError):
            write(a, batch.advance(b, 1), out)
        self.assertEqual(out.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
