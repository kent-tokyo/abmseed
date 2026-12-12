import unittest
from tools.experiment.checkpoint_report import render
from tools.experiment.checkpoint_fork_record import create
from tools.experiment.schelling_checkpoint import create as initial


class CheckpointReport(unittest.TestCase):
    def test_static_report_and_bad_digest(self):
        record=create(initial(16,16,80,30,75),40)
        page=render(record,4)
        self.assertIn('First decision difference',page)
        self.assertIn('Complete fork and result',page)
        self.assertNotIn('<script',page)
        self.assertNotIn('https://',page)
        with self.assertRaises(ValueError): render(dict(record,digest='0'*64),4)


if __name__ == '__main__': unittest.main()
