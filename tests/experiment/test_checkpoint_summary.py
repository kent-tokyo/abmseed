import unittest
from tools.experiment.checkpoint_summary import summarize
from tools.experiment.schelling_checkpoint import advance, create


class CheckpointSummary(unittest.TestCase):
    def test_summary_preserves_tick(self):
        initial=create(8,8,80,40,2**64-1)
        result=advance(initial,5)
        summary=summarize(result['checkpoint'])
        self.assertEqual(summary['seed'],str(2**64-1))
        self.assertEqual(summary['statistics'],result['statistics'])
        self.assertEqual(summarize(result['checkpoint']),summary)
        with self.assertRaises(ValueError): summarize(dict(initial,digest='0'*64))


if __name__ == '__main__': unittest.main()
