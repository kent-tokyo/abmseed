import unittest
from tools.experiment.checkpoint_compare_series import sample
from tools.experiment.checkpoint_fork import fork
from tools.experiment.schelling_checkpoint import advance, create


class CheckpointCompareSeries(unittest.TestCase):
    def test_samples_and_final_states(self):
        state=advance(create(8,8,80,30,17),2)['checkpoint'];branch=fork(state,70)
        rows=list(sample(state,branch,7,3))
        self.assertEqual([r['baseline']['statistics']['tick'] for r in rows],[5,8,9])
        self.assertEqual(rows[-1]['baseline'],advance(state,7))
        self.assertEqual(rows[-1]['treatment'],advance(branch,7))
        self.assertEqual(list(sample(state,branch,0,1)),[])
        with self.assertRaises(ValueError): list(sample(state,branch,1,0))


if __name__ == '__main__': unittest.main()
