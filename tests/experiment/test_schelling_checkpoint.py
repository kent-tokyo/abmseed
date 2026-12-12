import copy
import unittest
import abmseed
from tools.experiment.schelling_checkpoint import advance, capture, create, restore


class SchellingCheckpoint(unittest.TestCase):
    def test_chunked_advance(self):
        state=create(8,8,80,40,17)
        first=advance(state,3)
        second=advance(first['checkpoint'],7)
        direct=advance(state,10)
        self.assertEqual(second,direct)
        self.assertEqual(state,create(8,8,80,40,17))
        for n in (-1, True, 2**32):
            with self.assertRaises(ValueError): advance(state,n)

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
