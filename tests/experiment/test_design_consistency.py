import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.verify_evaluation import verify
from tools.experiment.bundle import create
from tools.experiment.compare_bundles import compare


def evaluation():
    d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
    return evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})


class DesignConsistency(unittest.TestCase):
    def test_invalid_design_point(self):
        value=evaluation();value['design']['points'][0]['density']=-1
        with self.assertRaises(ValueError): verify(value)
    def test_null_design_is_not_a_holdout(self):
        value=evaluation();value['design']=None
        with self.assertRaises(ValueError): verify(value)
    def test_candidate_sample_disagrees(self):
        value=evaluation();value['candidates'][0]['point']['density']+=.01
        with self.assertRaises(ValueError): verify(value)
    def test_candidate_index_outside_design(self):
        value=evaluation();value['candidates'][0]['index']=10
        with self.assertRaises(ValueError): verify(value)
    def test_missing_candidate(self):
        value=evaluation();value['candidates'].pop()
        with self.assertRaises(ValueError): verify(value)
    def test_boolean_bundle_candidate_id(self):
        b=create(evaluation(),.5,2)
        with self.assertRaises(ValueError): compare(b,b,True,0,1,.95,10)
    def test_float_bundle_candidate_id(self):
        b=create(evaluation(),.5,2)
        with self.assertRaises(ValueError): compare(b,b,1.0,0,1,.95,10)


if __name__ == '__main__': unittest.main()
