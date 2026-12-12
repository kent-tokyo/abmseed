import unittest
from tools.experiment import checkpoint_batch as cb
from tools.experiment.checkpoint_batch_report import render


class BatchReport(unittest.TestCase):
    def test_static_offline_report_and_integrity(self):
        b = cb.create(8, 8, 80, 30, [1, 2])
        f = cb.fork(b, 60)
        page = render(b, f)
        self.assertIn("Checkpoint batch comparison", page)
        self.assertEqual(page.count("<tr>"), 3)
        self.assertIn("Complete batches and comparison", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("https://", page)
        with self.assertRaises(ValueError):
            render(b, dict(f, digest="0" * 64))


if __name__ == "__main__":
    unittest.main()
