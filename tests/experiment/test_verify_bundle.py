import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create
from tools.experiment.verify_bundle import verify_bundle


class VerifyBundle(unittest.TestCase):
    def test_replay_and_tampering(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        bundle=create(ev,.5,2)
        self.assertEqual(verify_bundle(bundle)['outcomes'],4)
        bad=copy.deepcopy(bundle);bad['payload']['evaluation']['candidates'][0]['outcomes'][0]['statistics']['tick']=9
        with self.assertRaises(ValueError): verify_bundle(bad)


if __name__ == '__main__': unittest.main()
