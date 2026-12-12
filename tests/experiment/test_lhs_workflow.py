import csv
import io
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.calibration_score import score
from tools.experiment.rank_calibration import rank
from tools.experiment.rank_sensitivity import summarize
from tools.experiment.holdout import evaluate_holdout
from tools.experiment.holdout_interval import interval
from tools.experiment.calibration_csv import write


class LHSWorkflow(unittest.TestCase):
    def test_train_rank_holdout_and_interval(self):
        d=design({'samples':4,'seed':19,'dimensions':[{'name':'density','lower':60,'upper':90}, {'name':'threshold','lower':20,'upper':50}]})
        training=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2,3]})
        scored=score(training,.6)
        ranking=rank(scored,2)
        self.assertEqual(len(ranking['ranked']),2)
        self.assertEqual(summarize(scored)['valid'],4)
        out=io.StringIO(newline='');write(scored,out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))),4)
        holdout=evaluate_holdout(ranking,training,[4,5,6])
        a,b=(row['index'] for row in ranking['ranked'])
        result=interval(holdout,a,b,42,.95,100)
        self.assertEqual((result['valid'],result['excluded']), (3,0))
        self.assertLessEqual(result['lower'],result['upper'])
        self.assertEqual(score(holdout,.6)['scores'][0]['total'],3)


if __name__ == '__main__': unittest.main()
