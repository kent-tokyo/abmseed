import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create as training_bundle
from tools.experiment.holdout_bundle import create, check
from tools.experiment.digest import wrap


class HoldoutBundle(unittest.TestCase):
    def test_holdout_replay_and_seed_overlap(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        train=training_bundle(ev,.5,2)
        held=create(train,[3,4])
        self.assertEqual(check(held)['holdout']['seeds'],['3','4'])
        with self.assertRaises(ValueError): create(train,[2,3])
        bad=copy.deepcopy(held['payload']);bad['scores'][0]['valid']=999
        with self.assertRaisesRegex(ValueError,'mismatch'): check(wrap(bad))


if __name__ == '__main__': unittest.main()
