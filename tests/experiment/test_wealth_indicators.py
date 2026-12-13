import copy
import json
import math
import subprocess
import sys
import unittest

from tools.experiment import exchange_experiment as exchange
from tools.experiment import observed_calibration as calibration
from tools.experiment import wealth_indicators as w
from tools.experiment.digest import wrap


class WealthIndicators(unittest.TestCase):
    def test_known_inequality_statistics(self):
        x=[1,2,3,4]
        self.assertEqual(w.mean_absolute_deviation(x),1)
        self.assertEqual(w.median_absolute_deviation(x),1)
        self.assertEqual(w.interquartile_range(x),1.5)
        self.assertAlmostEqual(w.population_stddev(x),math.sqrt(1.25))
        self.assertAlmostEqual(w.coefficient_of_variation(x),math.sqrt(1.25)/2.5)
        self.assertAlmostEqual(w.relative_mean_deviation(x),.4)
        self.assertEqual(w.gini_coefficient(x),.25)
        self.assertEqual(w.hoover_index(x),.2)
        self.assertAlmostEqual(w.generalized_entropy_2(x),.1)
        self.assertAlmostEqual(w.jain_fairness(x),5/6)
        self.assertEqual(w.median_to_mean_ratio(x),1)
        self.assertEqual(w.sen_social_welfare(x),1.875)
        self.assertAlmostEqual(w.percentile_ratio(x),3.7/1.3)
        expected=-sum((v/10)*math.log(v/10) for v in x)
        self.assertAlmostEqual(w.shannon_wealth_entropy(x),expected)
        self.assertAlmostEqual(w.effective_wealth_holders(x),math.exp(expected))
        self.assertAlmostEqual(w.palma_ratio(list(range(1,11))),1)

    def test_poverty_and_domain_conventions(self):
        x=[0,0,10,10,30]
        self.assertEqual(w.poverty_headcount(x,10),.4)
        self.assertEqual(w.poverty_gap(x,10),.4)
        self.assertEqual(w.poverty_severity(x,10),.4)
        self.assertEqual(w.sen_poverty_index(x,10),.4)
        self.assertIsNone(w.watts_poverty_index(x,10))
        self.assertEqual(w.atkinson_index(x,1),1)
        self.assertEqual(w.atkinson_index(x,2),1)
        self.assertIsNone(w.mean_log_deviation(x))
        self.assertIsNone(w.palma_ratio(x))
        self.assertIsNone(w.percentile_ratio(x))
        self.assertEqual(w.poverty_headcount([10,20],10),0)
        self.assertEqual(w.sen_poverty_index([10,20],10),0)
        self.assertAlmostEqual(w.watts_poverty_index([1,2,4],4),(math.log(4)+math.log(2))/3)
        for fn in (w.coefficient_of_variation,w.relative_mean_deviation,w.gini_coefficient,w.hoover_index,
                   w.theil_t,w.mean_log_deviation,w.generalized_entropy_2,w.jain_fairness,w.median_to_mean_ratio,
                   w.sen_social_welfare,w.shannon_wealth_entropy,w.effective_wealth_holders,w.palma_ratio):
            with self.subTest(fn=fn.__name__): self.assertIsNone(fn([0,0]))
        self.assertIsNone(w.atkinson_index([0,0],1))

    def test_decomposition_scale_and_atkinson_continuity(self):
        x=[1,2,3,4]; groups=['a','a','b','b']
        result=w.theil_decomposition(x,groups)
        self.assertAlmostEqual(result['theil_t'],result['within']+result['between'])
        self.assertAlmostEqual(sum(row['between'] for row in result['groups']),result['between'])
        self.assertEqual([row['group'] for row in result['groups']],['a','b'])
        for fn in (w.gini_coefficient,w.hoover_index,w.theil_t,w.mean_log_deviation,w.jain_fairness,
                   w.generalized_entropy_2,w.coefficient_of_variation,w.relative_mean_deviation,w.palma_ratio):
            with self.subTest(fn=fn.__name__): self.assertAlmostEqual(fn(x),fn([v*10 for v in x]))
        self.assertAlmostEqual(w.atkinson_index(x,1),w.atkinson_index(x,1-1e-12),places=10)
        self.assertAlmostEqual(w.atkinson_index(x,1),w.atkinson_index(x,1+1e-12),places=10)
        self.assertEqual(w.atkinson_index([10,10,10],.5),0)
        base=2**53
        self.assertEqual(w.mean_absolute_deviation([base,base,base-1]),4/9)
        self.assertEqual(w.interquartile_range([base-3,base-2,base-1,base]),1.5)
        near=[2**53,2**53-1]
        self.assertGreater(w.theil_t(near),0)
        self.assertGreater(w.mean_log_deviation(near),0)
        self.assertGreater(w.atkinson_index(near,1),0)
        self.assertAlmostEqual(w.atkinson_index(near,1)/w.theil_t(near),1,places=12)
        decomposed=w.theil_decomposition(near,['a','b'])
        self.assertAlmostEqual(decomposed['theil_t']/decomposed['between'],1,places=12)
        with self.assertRaises(ValueError): w.theil_decomposition(x,['a'])

    def test_native_exchange_agreement_and_validation(self):
        cp=copy.deepcopy(exchange.initial(5,1,3)['payload'])
        cp['checkpoint']['balances']=[0,0,10,10,30]
        record=exchange.run(wrap(cp),[0])
        x=w.from_exchange(record,0)
        self.assertEqual(x,[0,0,10,10,30])
        self.assertAlmostEqual(w.gini_coefficient(x),exchange.snapshot(record,0)['gini'])
        for values in ([],[True],[1,-1],[2**53+1],[1,1.0]):
            with self.subTest(values=values),self.assertRaises(ValueError): w.gini_coefficient(values)
        with self.assertRaises(ValueError):w.atkinson_index([1,2],0)
        with self.assertRaises(ValueError):w.atkinson_index([1,2],1e-12)
        with self.assertRaises(ValueError):w.poverty_gap([1,2],0)
        with self.assertRaises(ValueError):w.percentile_ratio([1,2],.9,.1)
        with self.assertRaises(ValueError):w.from_exchange(record,True)

    def test_all_cli_operations(self):
        args={'atkinson_index':{'epsilon':.5},'poverty_headcount':{'line':3},'poverty_gap':{'line':3},
              'poverty_severity':{'line':3},'watts_poverty_index':{'line':3},'sen_poverty_index':{'line':3},
              'theil_decomposition':{'groups':['a','a','b','b']}}
        for name in w._NAMES:
            with self.subTest(name=name):
                p=subprocess.run([sys.executable,'-m','tools.experiment.wealth_indicators',name.replace('_','-')],
                                 input=json.dumps({'values':[1,2,3,4],**args.get(name,{})}),text=True,capture_output=True,check=True)
                json.loads(p.stdout)
        p=subprocess.run([sys.executable,'-m','tools.experiment.wealth_indicators','gini-coefficient'],
                         input='{"values":[1],"values":[2]}',text=True,capture_output=True)
        self.assertNotEqual(p.returncode,0)

    def test_subnormal_error_in_native_calibration(self):
        scenario={'width':3,'height':3,'seeds':[0],
                  'candidates':[{'id':0,'density':0,'threshold':0}],
                  'observations':[{'tick':0,'metric':'population','value':5e-324,'weight':1} for _ in range(4)]}
        score=calibration.evaluate(scenario)['payload']['results'][0]['score']
        self.assertEqual(score,{'weighted_mae':5e-324,'weighted_rmse':5e-324,'weighted_bias':-5e-324})

    def test_weighted_metrics_preserve_subnormal_and_cancellation(self):
        for n in (2,3,4,10):
            score=calibration._metrics([{'weight':1.0,'residual':5e-324} for _ in range(n)])
            self.assertEqual(score,{'weighted_mae':5e-324,'weighted_rmse':5e-324,'weighted_bias':5e-324})
        rows=[{'weight':1e-296,'residual':-1e104}, {'weight':1e-279,'residual':-1e-116},
              {'weight':1e-107,'residual':1e-85}]
        score=calibration._metrics(rows)
        from fractions import Fraction
        denominator=sum(Fraction(row['weight']) for row in rows)
        reference=sum(Fraction(row['weight'])*Fraction(row['residual']) for row in rows)/denominator
        self.assertEqual(score['weighted_bias'],float(reference))
        self.assertNotEqual(score['weighted_bias'],0)


if __name__=='__main__':
    unittest.main()
