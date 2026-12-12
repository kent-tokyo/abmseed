import unittest
from tools.experiment.rank_calibration import rank


class Ranking(unittest.TestCase):
    def test_ties_and_missing(self):
        rows = [{'index':n, 'mean_absolute_error':v} for n,v in enumerate([.4, .1, None, .1])]
        data = {'scores':rows, 'observed_share':.5, 'evaluation':{'engine_version':'0.1.0'}}
        result = rank(data, 2)
        self.assertEqual([r['index'] for r in result['ranked']], [1, 3])
        self.assertEqual(result['excluded'], 1)
        with self.assertRaises(ValueError): rank(data, 0)
        duplicate = dict(data, scores=[rows[0], rows[0]])
        with self.assertRaisesRegex(ValueError, 'indices'): rank(duplicate, 1)
        rows[0]['mean_absolute_error'] = float('nan')
        with self.assertRaises(ValueError): rank(data, 1)


if __name__ == '__main__': unittest.main()
