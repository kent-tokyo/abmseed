import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.verify_evaluation import verify


class VerifyEvaluation(unittest.TestCase):
    def test_replay_and_tampering(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90}, {'name':'threshold','lower':20,'upper':50}]})
        result=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,1]})
        self.assertEqual(verify(result)['outcomes'],4)
        bad=copy.deepcopy(result);bad['candidates'][1]['outcomes'][0]['statistics']['tick']=3
        with self.assertRaisesRegex(ValueError, 'statistics differ'): verify(bad)
        result_at_one=evaluate({'design':d,'width':8,'height':8,'steps':1,'seeds':[1]})
        result_at_one['candidates'][0]['outcomes'][0]['statistics']['tick']=True
        with self.assertRaisesRegex(ValueError, 'statistics differ'): verify(result_at_one)
        bad=copy.deepcopy(result);bad['candidates'].append(bad['candidates'][0])
        with self.assertRaisesRegex(ValueError, 'duplicate'): verify(bad)
        bad=copy.deepcopy(result);bad['engine_version']='wrong'
        with self.assertRaisesRegex(ValueError, 'version'): verify(bad)


if __name__ == '__main__': unittest.main()
