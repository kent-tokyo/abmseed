import unittest
from tools.experiment.calibration_score import score


def evaluation():
    return {'format_version':1,'seeds':['1','2'],'candidates':[{'index':0, 'parameters':{}, 'outcomes':[
        {'seed':'1','statistics':{'same_neighbor_share':0.2}}, {'seed':'2','statistics':{'same_neighbor_share':0.8}}]}]}


class CalibrationScore(unittest.TestCase):
    def test_mean_error_and_missing_data(self):
        e = evaluation()
        self.assertAlmostEqual(score(e, .4)['scores'][0]['mean_absolute_error'], .3)
        e['candidates'][0]['outcomes'][1]['statistics']['same_neighbor_share'] = None
        result = score(e, .4)['scores'][0]
        self.assertEqual((result['mean_absolute_error'], result['valid'], result['total']), (None, 1, 2))
        e['candidates'][0]['outcomes'][1]['seed'] = 'wrong'
        with self.assertRaises(ValueError): score(e, .4)
        with self.assertRaises(ValueError): score(evaluation(), float('nan'))
        duplicate=evaluation(); duplicate['candidates'].append(dict(duplicate['candidates'][0]))
        with self.assertRaisesRegex(ValueError, 'indices'): score(duplicate,.5)
        bad=evaluation(); bad['candidates'][0]['index']=True
        with self.assertRaises(ValueError): score(bad,.5)


if __name__ == '__main__': unittest.main()
