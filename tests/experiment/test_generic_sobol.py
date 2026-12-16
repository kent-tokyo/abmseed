import copy
import csv
import importlib.util
import io
import json
import math
import random
import unittest
from tools.experiment import generic_sobol as sobol
from tools.experiment.digest import wrap


def spec(**changes):
    base = {'model':'product', 'revision':'v1', 'parameters':[
        {'name':'x', 'lower':0, 'upper':1}, {'name':'y', 'lower':0, 'upper':1}, {'name':'z', 'lower':0, 'upper':1}],
        'base_samples':1024, 'second_order':True, 'design_seed':0}
    base.update(changes)
    return base


def product(parameters, seed):
    return {'outcome':parameters['x']*parameters['y'], 'offset':1e12 + parameters['x']*parameters['y']}


class ConfigurationTest(unittest.TestCase):
    def test_invalid_configurations_before_optional_imports(self):
        invalid = [spec(base_samples=3), spec(base_samples=True), spec(design_seed=-1), spec(second_order=1),
                   spec(parameters=[]), spec(parameters=[{'name':'x','lower':0,'upper':1}]*2),
                   spec(parameters=[{'name':'x','lower':0,'upper':1},{'name':'y','lower':1,'upper':1}]),
                   spec(parameters=[{'name':'x','lower':0,'upper':True},{'name':'y','lower':0,'upper':1}])]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError): sobol.create_design(raw)


@unittest.skipUnless(importlib.util.find_spec('SALib'), 'optional SALib is not installed')
class GenericSobolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = sobol.create_design(spec())
        cls.evaluation = sobol.evaluate(cls.design, product, [0,2**64-1])
        cls.analysis = sobol.analyze(cls.evaluation, 'outcome', resamples=40, seed=0)

    def test_analytic_product_indices_and_interactions(self):
        first = {x['parameter']:x['estimate'] for x in sobol.first_order(self.analysis,self.evaluation)}
        total = {x['parameter']:x['estimate'] for x in sobol.total_order(self.analysis,self.evaluation)}
        pairs = {(x['parameter'],x['other']):x['estimate'] for x in sobol.second_order(self.analysis,self.evaluation)}
        for name in ('x','y'):
            self.assertAlmostEqual(first[name],3/7,delta=.06)
            self.assertAlmostEqual(total[name],4/7,delta=.06)
        self.assertAlmostEqual(first['z'],0,delta=.03)
        self.assertAlmostEqual(total['z'],0,delta=.03)
        self.assertAlmostEqual(pairs['x','y'],1/7,delta=.06)
        self.assertAlmostEqual(pairs['x','z'],0,delta=.06)
        self.assertAlmostEqual(pairs['y','z'],0,delta=.06)
        self.assertEqual(sobol.rank_parameters(self.analysis,self.evaluation)[-1]['parameter'],'z')
        self.assertEqual(len(sobol.rank_interactions(self.analysis,self.evaluation)),3)
        self.assertEqual(len(sobol.confidence_intervals(self.analysis,self.evaluation,'second')),3)

    def test_replay_seed_zero_and_csv(self):
        self.assertTrue(sobol.replay_design(self.design))
        self.assertTrue(sobol.replay_evaluation(self.evaluation,product))
        self.assertEqual(self.analysis, sobol.analyze(self.evaluation,'outcome',resamples=40,seed=0))
        self.assertEqual(len(sobol.design_points(self.design)), 8192)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(sobol.design_csv(self.design))))),8192)
        samples = sobol.sample_rows(self.evaluation)
        self.assertEqual(len(samples),16384)
        self.assertEqual(samples[1]['seed'],str(2**64-1))
        self.assertEqual(len(list(csv.DictReader(io.StringIO(sobol.samples_csv(self.evaluation))))),16384)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(sobol.indices_csv(self.analysis,self.evaluation))))),9)
        info = sobol.describe(self.evaluation)
        self.assertEqual(info['simulations'],16384)
        self.assertEqual(info['seeds'],['0',str(2**64-1)])
        self.assertTrue(info['second_order'])

    def test_stochastic_seeds_and_independent_reevaluation(self):
        design = sobol.create_design(spec(base_samples=16,second_order=False))
        def stochastic(p,seed): return {'y':p['x'] + .01*random.Random(seed).random()}
        evaluation = sobol.evaluate(design,stochastic,[1,2])
        independent = sobol.reevaluate_independent(evaluation,stochastic,[3,4])
        self.assertEqual(sobol.inspect_evaluation(independent)['seeds'],['3','4'])
        self.assertTrue(sobol.replay_evaluation(evaluation,stochastic))
        with self.assertRaises(ValueError): sobol.reevaluate_independent(evaluation,stochastic,[2,3])
        stats = sobol.analyze(evaluation,'y',resamples=16,seed=1)
        with self.assertRaises(ValueError): sobol.second_order(stats,evaluation)
        self.assertEqual(sobol.inspect_analysis(stats,evaluation)['second'],[])
        offset = sobol.analyze(self.evaluation,'offset',resamples=40,seed=0)
        original = sobol.first_order(self.analysis,self.evaluation)
        shifted = sobol.first_order(offset,self.evaluation)
        for a,b in zip(original,shifted): self.assertAlmostEqual(a['estimate'],b['estimate'],delta=.003)

    def test_validation_integrity_and_edge_cases(self):
        before = copy.deepcopy(self.design)
        altered = copy.deepcopy(self.design)
        altered['payload']['points'][1][0] += .001
        with self.assertRaises(ValueError): sobol.inspect_design(altered)
        changed = copy.deepcopy(altered['payload'])
        with self.assertRaises(ValueError): sobol.inspect_design(wrap(changed))
        self.assertEqual(before,self.design)
        changed = copy.deepcopy(self.evaluation['payload'])
        changed['outputs'][0][0]['outcome'] = float('nan')
        with self.assertRaises(ValueError): wrap(changed)
        with self.assertRaises(ValueError): sobol.evaluate(self.design, product, [1,1])
        with self.assertRaises(ValueError): sobol.evaluate(self.design, lambda p,s:{'v':None}, [1])
        with self.assertRaises(ValueError): sobol.analyze(self.evaluation,'missing',resamples=10)
        with self.assertRaises(ValueError): sobol.analyze(self.evaluation,'outcome',resamples=1000)
        other = sobol.evaluate(sobol.create_design(spec(base_samples=4,second_order=False)), lambda p,s:{'y':1}, [1])
        with self.assertRaises(ValueError): sobol.analyze(other,'y',resamples=4)
        with self.assertRaises(ValueError): sobol.inspect_analysis(self.analysis,other)
        hybrid_only = copy.deepcopy(self.evaluation['payload'])
        stride = 8
        for index, row in enumerate(hybrid_only['outputs']):
            for sample in row:
                sample['outcome'] = 0.0 if index % stride in (0, stride-1) else 1.0
        with self.assertRaisesRegex(ValueError, 'variance'):
            sobol.analyze(wrap(hybrid_only), 'outcome', resamples=4)

    def test_small_scale_metrics_and_reserved_csv_names(self):
        config = spec(base_samples=256, second_order=False, design_seed=2**64-1)
        config['parameters'][0]['name'] = 'row'
        config['parameters'][1]['name'] = 'seed'
        design = sobol.create_design(config)
        self.assertTrue(sobol.replay_design(design))
        header = next(csv.reader(io.StringIO(sobol.design_csv(design))))
        self.assertEqual(header, ['row','parameter:row','parameter:seed','parameter:z'])
        evaluation = sobol.evaluate(design, lambda p,s:{'normal':p['row']+p['seed'], 'tiny':1e-300*(p['row']+p['seed'])}, [1])
        normal = sobol.first_order(sobol.analyze(evaluation,'normal',resamples=20,seed=3),evaluation)
        tiny = sobol.first_order(sobol.analyze(evaluation,'tiny',resamples=20,seed=3),evaluation)
        for a,b in zip(normal,tiny): self.assertAlmostEqual(a['estimate'],b['estimate'],places=12)

    def test_ishigami_nonlinear_analytic_indices(self):
        config = {'model':'ishigami','revision':'v1', 'parameters':[
            {'name':name, 'lower':-math.pi, 'upper':math.pi} for name in ('x','y','z')],
            'base_samples':1024,'second_order':True,'design_seed':13}
        def ishigami(p,seed):
            return {'outcome':math.sin(p['x'])+7*math.sin(p['y'])**2+.1*p['z']**4*math.sin(p['x'])}
        design = sobol.create_design(config)
        evaluation = sobol.evaluate(design,ishigami,[1])
        result = sobol.analyze(evaluation,'outcome',resamples=32,seed=0)
        variance = .5 + 49/8 + .1*math.pi**4/5 + .01*math.pi**8/18
        first = [.5*(1+.1*math.pi**4/5)**2/variance, (49/8)/variance, 0]
        interaction = .01*math.pi**8*(1/18-1/50)/variance
        total = [first[0]+interaction,first[1],interaction]
        for row, expected in zip(sobol.first_order(result,evaluation),first):
            self.assertAlmostEqual(row['estimate'],expected,delta=.08)
        for row, expected in zip(sobol.total_order(result,evaluation),total):
            self.assertAlmostEqual(row['estimate'],expected,delta=.08)
        self.assertAlmostEqual(sobol.second_order(result,evaluation)[1]['estimate'],interaction,delta=.08)

    def test_native_schelling_integration(self):
        import abmseed
        design = sobol.create_design({'model':'schelling','revision':'v1','parameters':[
            {'name':'density','lower':50,'upper':80},{'name':'threshold','lower':20,'upper':60}],
            'base_samples':16,'second_order':False,'design_seed':17})
        def simulator(p,seed):
            result = abmseed.Schelling(8,8,int(p['density']),int(p['threshold']),seed).step(3)
            return {'population':result['population']}
        evaluation = sobol.evaluate(design,simulator,[1,2])
        analysis = sobol.analyze(evaluation,'population',resamples=16,seed=3)
        self.assertEqual(len(sobol.total_order(analysis,evaluation)),2)
        self.assertTrue(sobol.replay_evaluation(evaluation,simulator))
