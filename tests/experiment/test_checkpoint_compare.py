import unittest
from tools.experiment.checkpoint_compare import compare
from tools.experiment.checkpoint_fork import fork
from tools.experiment.schelling_checkpoint import advance, create


class CompareCheckpoints(unittest.TestCase):
    def test_same_state_and_different_tick(self):
        original=advance(create(8,8,80,30,17),4)['checkpoint'];other=fork(original,70)
        result=compare(original,other)
        self.assertEqual((result['agents_moved'],result['different_cells']),(0,0))
        self.assertEqual((result['baseline_threshold'],result['treatment_threshold']),(30,70))
        later=advance(other,1)['checkpoint']
        with self.assertRaisesRegex(ValueError,'tick'): compare(original,later)


if __name__ == '__main__': unittest.main()
