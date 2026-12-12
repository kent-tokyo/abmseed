import copy
import unittest
import abmseed
from tools.experiment.schelling_checkpoint import capture, create, restore


class SchellingCheckpoint(unittest.TestCase):
    def test_restore_and_corruption(self):
        state=create(8,8,80,40,2**64-1)
        original=abmseed.Schelling(8,8,80,40,2**64-1)
        recovered=restore(state)
        self.assertEqual(original.snapshot(), recovered.snapshot())
        self.assertEqual(original.step(4), recovered.step(4))
        self.assertEqual(original.agent_positions(), recovered.agent_positions())
        broken=copy.deepcopy(capture(recovered))
        broken['payload']['checkpoint']['tick']='0'
        with self.assertRaises(ValueError): restore(broken)


if __name__ == '__main__': unittest.main()
