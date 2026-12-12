import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create, inspect
from tools.experiment.digest import wrap


class Bundle(unittest.TestCase):
    def test_round_trip_and_recomputed_derivations(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90}, {'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        bundle=create(ev,.5,2)
        self.assertEqual(len(inspect(bundle)['ranking']['ranked']),2)
        bad=copy.deepcopy(bundle);bad['payload']['scores'][0]['mean_absolute_error']=0
        with self.assertRaisesRegex(ValueError,'digest mismatch'): inspect(bad)
        forged=wrap(bad['payload'])
        with self.assertRaisesRegex(ValueError,'derived data'): inspect(forged)


if __name__ == '__main__': unittest.main()
