import unittest
from tools.experiment.rank_sensitivity import ranks, summarize


class RankSensitivity(unittest.TestCase):
    def test_ties_missing_and_constants(self):
        self.assertEqual(ranks([4,1,1,7]), [3, 1.5, 1.5, 4])
        rows = [{'parameters':{'density':n, 'threshold':4}, 'mean_absolute_error':v}
                for n,v in [(0,0),(1,1),(2,2),(3,None)]]
        result = summarize({'scores':rows})
        self.assertAlmostEqual(result['correlations']['density'], 1)
        self.assertIsNone(result['correlations']['threshold'])
        self.assertEqual((result['valid'], result['excluded']), (3,1))
        rows[0]['mean_absolute_error'] = float('nan')
        with self.assertRaises(ValueError): summarize({'scores':rows})
        self.assertEqual(summarize({'scores':[]})['correlations'], {'density':None, 'threshold':None})


if __name__ == '__main__': unittest.main()
