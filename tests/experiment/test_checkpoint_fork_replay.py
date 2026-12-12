import copy
import unittest
from tools.experiment.checkpoint_fork_record import create as fork
from tools.experiment.checkpoint_fork_replay import create,check
from tools.experiment.digest import wrap
from tools.experiment.schelling_checkpoint import create as initial


class CheckpointForkReplay(unittest.TestCase):
    def test_replay_and_forged_result(self):
        record=create(fork(initial(16,16,80,30,75),40),5)
        self.assertEqual(check(record)['steps'],5)
        bad=copy.deepcopy(record['payload']);bad['result']['start_tick']='999'
        with self.assertRaisesRegex(ValueError,'replay result differs'): check(wrap(bad))
        with self.assertRaises(ValueError): check(dict(record,digest='0'*64))


if __name__ == '__main__': unittest.main()
