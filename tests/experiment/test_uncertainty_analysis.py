import json
import math
import subprocess
import sys
import unittest

from tools.experiment import uncertainty_analysis as u


class UncertaintyAnalysis(unittest.TestCase):
    def test_single_sample_intervals(self):
        data = [1,2,3,4,5]
        expected = {'mean_interval':3, 'median_interval':3, 'variance_interval':2.5,
                    'stddev_interval':math.sqrt(2.5), 'mad_interval':1, 'gini_interval':4/15}
        for name, estimate in expected.items():
            with self.subTest(name=name):
                result = getattr(u,name)(data,seed=5,resamples=20)
                self.assertAlmostEqual(result['estimate'],estimate)
                self.assertLessEqual(result['lower'],result['upper'])
                self.assertEqual(result,getattr(u,name)(data,seed=5,resamples=20))
        self.assertEqual(u.quantile_interval(data,.25,resamples=5)['estimate'],2)
        self.assertEqual(u.trimmed_mean_interval(data,.2,resamples=5)['estimate'],3)
        plain=u.mean_interval(data,seed=3,resamples=20)
        basic=u.mean_interval(data,seed=3,resamples=20,method='basic')
        self.assertAlmostEqual(basic['lower'],2*plain['estimate']-plain['upper'])
        self.assertAlmostEqual(basic['upper'],2*plain['estimate']-plain['lower'])

    def test_paired_and_independent_intervals(self):
        left=[1,2,3,4,5,6,7,8]
        right=[2,4,4,6,6,8,8,10]
        self.assertEqual(u.paired_mean_interval(left,right,resamples=5)['estimate'],1.5)
        self.assertEqual(u.paired_median_interval(left,right,resamples=5)['estimate'],1.5)
        self.assertGreater(u.paired_effect_interval(left,right,resamples=5)['estimate'],0)
        self.assertEqual(u.independent_mean_interval(left,right,resamples=5)['estimate'],1.5)
        self.assertEqual(u.independent_median_interval(left,right,resamples=5)['estimate'],1.5)
        self.assertAlmostEqual(u.independent_mean_ratio_interval(left,right,resamples=5)['estimate'],6/4.5)
        self.assertAlmostEqual(u.pearson_interval(left,left,resamples=5)['estimate'],1)
        # Order cannot change treatment-minus-baseline semantics.
        self.assertEqual(u.paired_mean_interval(right,left,resamples=5)['estimate'],-1.5)
        base = 10**16
        self.assertEqual(u.independent_mean_interval([base,base+2],[base+2,base+4],resamples=5)['estimate'], 2)
        self.assertEqual(u.independent_median_interval([base,base+2],[base+2,base+4],resamples=5)['estimate'], 2)

    def test_binary_and_auc(self):
        left=[0,1]*10
        right=[0,1,1,1]*5
        self.assertEqual(u.proportion_interval(left,resamples=5)['estimate'],.5)
        self.assertEqual(u.paired_proportion_interval(left,right,resamples=5)['estimate'],.25)
        self.assertEqual(u.risk_difference_interval(left,right,resamples=5)['estimate'],.25)
        self.assertEqual(u.risk_ratio_interval(left,right,resamples=5)['estimate'],1.5)
        self.assertEqual(u.odds_ratio_interval(left,right,resamples=5)['estimate'],3)
        self.assertEqual(u.auc_interval([0,1,2],[1,2,3],resamples=5)['estimate'],7/9)
        self.assertEqual(u.auc_interval([1,1],[1,1],resamples=5)['estimate'],.5)
        wilson=u.wilson_interval(5,10)
        self.assertAlmostEqual(wilson['lower'],.236593090512564,places=12)
        self.assertAlmostEqual(wilson['upper'],.763406909487436,places=12)
        self.assertEqual(u.wilson_interval(0,10)['lower'],0)
        self.assertEqual(u.wilson_interval(10,10)['upper'],1)

    def test_permutation_and_multiple_testing(self):
        a,b=[0,1,2,3],[3,4,5,6]
        for fn in (u.paired_permutation_test,u.independent_permutation_test):
            result=fn(a,b,seed=9,resamples=99)
            self.assertEqual(result,fn(a,b,seed=9,resamples=99))
            self.assertEqual(result['estimate'],3)
            self.assertGreaterEqual(result['p_value'],.01)
            self.assertLessEqual(result['p_value'],1)
            self.assertEqual(result['p_value'],(result['extreme']+1)/100)
        p=[.01,.04,.03,.002]
        self.assertEqual(u.bonferroni(p),[.04,.16,.12,.008])
        expected=[.02,.04,.04,.008]
        for actual, value in zip(u.benjamini_hochberg(p),expected): self.assertAlmostEqual(actual,value)
        for actual, value in zip(u.holm(p),[.03,.06,.06,.008]): self.assertAlmostEqual(actual,value)
        self.assertEqual(u.holm([]),[])

    def test_permutation_matches_small_exact_distributions(self):
        # Exact two-sided probabilities: 2/6 label allocations and 2/16 sign patterns.
        independent = u.independent_permutation_test([0,1],[2,3],seed=47,resamples=20000)
        paired = u.paired_permutation_test([0,0,0,0],[1,1,1,1],seed=47,resamples=20000)
        self.assertAlmostEqual(independent['p_value'], 1/3, delta=.02)
        self.assertAlmostEqual(paired['p_value'], 1/8, delta=.02)

    def test_boundaries_and_degenerate_resamples(self):
        for fn in (u.mean_interval,u.median_interval,u.variance_interval):
            for data in ([],[1],[1,float('nan')],[1,True],[1,10**400]):
                with self.subTest(fn=fn,data=data), self.assertRaises(ValueError): fn(data,resamples=1)
        with self.assertRaises(ValueError): u.mean_interval([1,2],resamples=True)
        with self.assertRaises(ValueError): u.mean_interval([1,2],resamples=100_001)
        with self.assertRaises(ValueError): u.mean_interval([1,2],confidence=1)
        with self.assertRaises(ValueError): u.gini_interval([0,0],resamples=1)
        with self.assertRaises(ValueError): u.gini_interval([-1,2],resamples=1)
        with self.assertRaises(ValueError): u.risk_ratio_interval([0,0],[1,1],resamples=1)
        with self.assertRaises(ValueError): u.odds_ratio_interval([1,1],[1,1],resamples=1)
        with self.assertRaises(ValueError): u.pearson_interval([1,1],[2,3],resamples=1)
        with self.assertRaises(ValueError): u.paired_mean_interval([1,2],[1,2,3],resamples=1)
        with self.assertRaises(ValueError): u.proportion_interval([True,False],resamples=1)
        with self.assertRaises(ValueError): u.holm([float('nan')])
        with self.assertRaises(ValueError): u.wilson_interval(True,10)
        # Full validation happens even if a statistic is undefined.
        with self.assertRaises(ValueError): u.mean_interval([1,2],method='unknown',resamples=1)

    def test_all_cli_operations(self):
        data=[1,2,3,4,5,6,7,8]
        paired=[2,4,4,6,6,8,8,10]
        binary=[0,1]*10
        binary2=[0,1,1,1]*5
        args={name:{'values':data,'resamples':5} for name in u._NAMES[:8]}
        args['quantile_interval']['probability']=.5
        args.update({name:{'left':data,'right':paired,'resamples':5} for name in
                     ('paired_mean_interval','paired_median_interval','paired_effect_interval','independent_mean_interval',
                      'independent_median_interval','independent_mean_ratio_interval','pearson_interval',
                      'paired_permutation_test','independent_permutation_test')})
        args['proportion_interval']={'values':binary,'resamples':5}
        for name in ('paired_proportion_interval','risk_difference_interval','risk_ratio_interval','odds_ratio_interval'):
            args[name]={'left':binary,'right':binary2,'resamples':5}
        args['auc_interval']={'negative':[0,1,2],'positive':[1,2,3],'resamples':5}
        for name in ('benjamini_hochberg','holm','bonferroni'): args[name]={'values':[.01,.1]}
        args['wilson_interval']={'successes':5,'trials':10}
        self.assertEqual(set(args),set(u._NAMES))
        for name in u._NAMES:
            with self.subTest(name=name):
                result=subprocess.run([sys.executable,'-m','tools.experiment.uncertainty_analysis',name.replace('_','-')],
                                      input=json.dumps(args[name]),text=True,capture_output=True,check=True)
                json.loads(result.stdout)


if __name__ == '__main__':
    unittest.main()
