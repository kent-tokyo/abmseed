import unittest
from tools.experiment.checkpoint_series import sample
from tools.experiment.schelling_checkpoint import advance, create


class CheckpointSeries(unittest.TestCase):
    def test_samples_and_final_state(self):
        state=advance(create(8,8,80,40,17),2)['checkpoint']
        series=list(sample(state,7,3))
        self.assertEqual([r['statistics']['tick'] for r in series],[5,8,9])
        self.assertEqual(series[-1],advance(state,7))
        self.assertEqual(list(sample(state,0,3)),[])
        with self.assertRaises(ValueError): list(sample(state,1,0))


if __name__ == '__main__': unittest.main()
