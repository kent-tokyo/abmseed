import copy
import unittest
from tools.experiment.checkpoint_fork_record import create, inspect
from tools.experiment.digest import wrap
from tools.experiment.schelling_checkpoint import create as initial


class ForkRecord(unittest.TestCase):
    def test_recompute_and_validate(self):
        state=initial(8,8,80,30,1);record=create(state,70)
        self.assertEqual(inspect(record)['branch']['payload']['checkpoint']['threshold'],70)
        bad=copy.deepcopy(record['payload']);bad['threshold']=50
        with self.assertRaisesRegex(ValueError,'fork does not match'): inspect(wrap(bad))
        with self.assertRaises(ValueError): inspect(dict(record,digest='0'*64))


if __name__ == '__main__': unittest.main()
