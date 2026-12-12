"""Ensure derived artifacts cannot drift when their inputs are modified."""
import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.calibration_score import score
from tools.experiment.rank_calibration import rank
from tools.experiment.holdout import evaluate_holdout
from tools.experiment.bundle import create
from tools.experiment.compare_bundles import compare


def training():
    spec={'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]}
    d=design(spec);evaluation=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
    return d,evaluation


class ResultFidelity(unittest.TestCase):
    def test_evaluation_detaches_design_and_points(self):
        d,evaluation=training();expected=copy.deepcopy(evaluation)
        d['points'][0]['density']=1
        self.assertEqual(evaluation,expected)

    def test_scoring_detaches_input(self):
        _,evaluation=training();result=score(evaluation,.5);expected=copy.deepcopy(result)
        evaluation['candidates'][0]['parameters']['density']=1
        self.assertEqual(result,expected)
        result['evaluation']['candidates'][0]['parameters']['density']=2
        self.assertEqual(result['scores'][0]['parameters'],expected['scores'][0]['parameters'])

    def test_ranking_detaches_score_rows(self):
        _,evaluation=training();scored=score(evaluation,.5);result=rank(scored,2);expected=copy.deepcopy(result)
        scored['scores'][0]['parameters']['density']=1
        self.assertEqual(result,expected)

    def test_holdout_detaches_training_and_ranking(self):
        _,evaluation=training();ranking=rank(score(evaluation,.5),2)
        result=evaluate_holdout(ranking,evaluation,[3]);expected=copy.deepcopy(result)
        evaluation['seeds'][0]='999';ranking['ranked'][0]['parameters']['density']=1
        self.assertEqual(result,expected)

    def test_bundle_comparison_detaches_parameters(self):
        _,evaluation=training();bundle=create(evaluation,.5,2)
        result=compare(bundle,bundle,0,1,9,.95,20);expected=copy.deepcopy(result)
        bundle['payload']['evaluation']['candidates'][0]['parameters']['density']=1
        self.assertEqual(result,expected)


if __name__ == '__main__': unittest.main()
