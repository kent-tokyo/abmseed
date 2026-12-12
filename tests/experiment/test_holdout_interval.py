import unittest
from tools.experiment.holdout_interval import interval


def data():
    def candidate(i, values):
        return {'index':i, 'outcomes':[{'seed':str(s), 'statistics':{'same_neighbor_share':v}} for s,v in enumerate(values)]}
    return {'seeds':['0','1','2'], 'candidates':[candidate(0,[0.1,0.2,None]), candidate(1,[0.3,0.4,0.5])]}


class HoldoutInterval(unittest.TestCase):
    def test_pairs_reproducibility_and_missing(self):
        a = interval(data(),0,1,17,.95,100)
        self.assertEqual(a, interval(data(),0,1,17,.95,100))
        self.assertAlmostEqual(a['mean_difference'], .2)
        self.assertEqual((a['valid'],a['excluded']), (2,1))
        with self.assertRaises(ValueError): interval(data(),0,2,17,.95,100)
        with self.assertRaises(ValueError): interval(data(),0,1,17,1,100)
        broken = data(); broken['candidates'][1]['outcomes'][0]['seed'] = 'wrong'
        with self.assertRaises(ValueError): interval(broken,0,1,17,.95,100)


if __name__ == '__main__': unittest.main()
