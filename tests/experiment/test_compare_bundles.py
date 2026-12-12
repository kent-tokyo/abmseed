import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create
from tools.experiment.compare_bundles import compare


class CompareBundles(unittest.TestCase):
    def test_identical_and_seed_mismatch(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        a=create(ev,.5,2)
        r=compare(a,a,0,0,9,.95,100)
        self.assertEqual((r['interval']['mean_difference'],r['interval']['lower'],r['interval']['upper']),(0,0,0))
        comparison=compare(a,a,1,0,9,.95,100)
        self.assertEqual((comparison['interval']['baseline_index'],comparison['interval']['treatment_index']),(1,0))
        other=copy.deepcopy(ev);other['seeds'].reverse()
        for c in other['candidates']: c['outcomes'].reverse()
        b=create(other,.5,2)
        with self.assertRaisesRegex(ValueError,'seeds'): compare(a,b,0,0,9,.95,100)


if __name__ == '__main__': unittest.main()
