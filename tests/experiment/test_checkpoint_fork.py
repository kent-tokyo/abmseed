import unittest
from tools.experiment.checkpoint_fork import fork
from tools.experiment.schelling_checkpoint import advance, create, restore


class ForkCheckpoint(unittest.TestCase):
    def test_state_and_future(self):
        original=advance(create(16,16,80,30,17),4)['checkpoint']
        unchanged=fork(original,30);modified=fork(original,70)
        self.assertEqual(unchanged,original)
        a,b=restore(original),restore(modified)
        self.assertEqual(a.snapshot(),b.snapshot())
        self.assertEqual(a.agent_positions(),b.agent_positions())
        self.assertEqual(a.step(0)['tick'],b.step(0)['tick'])
        self.assertEqual(advance(original,4),advance(unchanged,4))
        self.assertEqual(original['payload']['checkpoint']['threshold'],30)
        for invalid in (-1,101,True,2.5):
            with self.assertRaises(ValueError): fork(original,invalid)


if __name__ == '__main__': unittest.main()
