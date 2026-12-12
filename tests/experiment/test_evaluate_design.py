import unittest
from unittest.mock import patch
import abmseed
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate


class EvaluateDesign(unittest.TestCase):
    def test_seed_order_and_actual_model(self):
        d = design({'samples':3,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        spec = {'design':d, 'width':8, 'height':8, 'steps':3, 'seeds':[2**64-1, 0, 0]}
        result = evaluate(spec)
        self.assertEqual(result['seeds'], [str(2**64-1), '0', '0'])
        for candidate in result['candidates']:
            p = candidate['parameters']
            for row in candidate['outcomes']:
                expected = abmseed.Schelling(8,8,p['density'],p['threshold'],int(row['seed'])).step(3)
                self.assertEqual(row['statistics'], expected)
        with self.assertRaises(ValueError): evaluate(dict(spec, seeds=[True]))
        with self.assertRaises(ValueError): evaluate(dict(spec, seeds=[]))
        duplicate = dict(d, points=[d['points'][0], d['points'][0]])
        original = abmseed.Schelling
        with patch('tools.experiment.evaluate_design.abmseed.Schelling', wraps=original) as model:
            repeated = evaluate(dict(spec, design=duplicate, seeds=[0, 0]))
            self.assertEqual(model.call_count, 1)
        repeated['candidates'][0]['outcomes'][0]['statistics']['tick'] = -1
        self.assertEqual(repeated['candidates'][1]['outcomes'][1]['statistics']['tick'], 3)
        invalid = dict(d, dimensions=[dict(axis, upper=200) for axis in d['dimensions']],
                       points=[d['points'][0], {'density': 150, 'threshold': 30}])
        with patch('tools.experiment.evaluate_design.abmseed.Schelling') as model:
            with self.assertRaises(ValueError): evaluate(dict(spec, design=invalid))
            model.assert_not_called()


if __name__ == '__main__': unittest.main()
