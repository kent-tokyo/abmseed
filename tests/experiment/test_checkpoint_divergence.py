import unittest
import abmseed
from tools.experiment.checkpoint_divergence import find
from tools.experiment.checkpoint_fork import fork
from tools.experiment.schelling_checkpoint import advance, create


class CheckpointDivergence(unittest.TestCase):
    def test_first_difference_matches_record(self):
        record=abmseed.create_record(32,32,80,[30,40],75,4)
        initial=create(32,32,80,30,75)
        result=find(initial,fork(initial,40),4)
        expected=abmseed.replay_record(record)
        self.assertEqual(result['first_decision'],expected['first_decision'])
        self.assertEqual(result['first_movement'],expected['first_movement'])
        self.assertEqual(result['baseline'],advance(initial,4)['checkpoint'])
        self.assertIsNone(find(initial,initial,4)['first_decision'])
        with self.assertRaises(ValueError): find(initial,advance(initial,1)['checkpoint'],1)


if __name__ == '__main__': unittest.main()
