import copy
import csv
import importlib.util
import io
import math
import random
import unittest
from tools.experiment import generic_morris as morris
from tools.experiment.digest import wrap


def spec(**changes):
    base = {'model':'linear', 'revision':'v1', 'parameters':[
        {'name':'x','lower':-2,'upper':2},{'name':'y','lower':1,'upper':3},{'name':'z','lower':-5,'upper':5}],
        'trajectories':64,'levels':4,'design_seed':0}
    base.update(changes)
    return base


def linear(p, seed):
    value = 2*p['x']+3*p['y']
    return {'value':value, 'tiny':1e-300*value, 'offset':1e12+value}


class ConfigurationTest(unittest.TestCase):
    def test_bad_configuration_without_salib(self):
        invalid = [spec(trajectories=1), spec(trajectories=True), spec(levels=3), spec(levels=5),
                   spec(design_seed=-1), spec(parameters=[]),
                   spec(parameters=[{'name':'x','lower':0,'upper':1}]*2),
                   spec(parameters=[{'name':'x','lower':0,'upper':1},{'name':'y','lower':1,'upper':1}]),
                   spec(parameters=[{'name':'x','lower':1e6-1e-9,'upper':1e6},{'name':'y','lower':0,'upper':1}])]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError): morris.create_design(raw)


@unittest.skipUnless(importlib.util.find_spec('SALib'), 'optional SALib is not installed')
class MorrisWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = morris.create_design(spec())
        cls.evaluation = morris.evaluate(cls.design,linear,[0,2**64-1])
        cls.analysis = morris.analyze(cls.evaluation,'value',resamples=64,seed=0)

    def test_linear_effects_against_analytic_solution(self):
        expected = {'x':8,'y':6,'z':0}
        self.assertEqual(len(morris.elementary_effects(self.analysis,self.evaluation)), 64*3)
        for item in morris.elementary_effects(self.analysis,self.evaluation):
            self.assertAlmostEqual(item['effect'],expected[item['parameter']],places=11)
        for item in morris.mu(self.analysis,self.evaluation):
            self.assertAlmostEqual(item['value'],expected[item['parameter']],places=11)
        for item in morris.mu_star(self.analysis,self.evaluation):
            self.assertAlmostEqual(item['value'],abs(expected[item['parameter']]),places=11)
        for item in morris.sigma(self.analysis,self.evaluation): self.assertAlmostEqual(item['value'],0,places=11)
        self.assertEqual([row['parameter'] for row in morris.rank_parameters(self.analysis,self.evaluation)],['x','y','z'])
        self.assertEqual(len(morris.confidence_intervals(self.analysis,self.evaluation)),3)

    def test_nonlinear_interactions_with_independent_manual_effects(self):
        design = morris.create_design(spec(trajectories=32, levels=6))
        evaluation = morris.evaluate(design,lambda p,s:{'product':p['x']*p['y']},[1])
        analysis = morris.analyze(evaluation,'product',resamples=32,seed=8)
        effects = morris.elementary_effects(analysis,evaluation)
        values = [e['effect'] for e in effects if e['parameter']=='x']
        self.assertGreater(max(values)-min(values),1)
        self.assertGreater(next(x['value'] for x in morris.sigma(analysis,evaluation) if x['parameter']=='x'),0)
        points = morris.inspect_design(design)['points']
        for effect in effects:
            trajectory = effect['trajectory']
            start = trajectory*4
            for i in range(3):
                before,after = points[start+i],points[start+i+1]
                changed = [j for j in range(3) if before[j] != after[j]][0]
                if ('x','y','z')[changed] == effect['parameter']:
                    delta = (after[changed]-before[changed])/([4,2,10][changed])
                    self.assertAlmostEqual(effect['effect'],(after[0]*after[1]-before[0]*before[1])/delta,places=10)
                    break

    def test_agrees_with_salib_on_well_scaled_problem(self):
        import numpy as np
        from SALib.analyze import morris as reference
        design = morris.create_design(spec(trajectories=32, levels=6))
        evaluation = morris.evaluate(design,lambda p,s:{'product':p['x']*p['y']},[1])
        actual = morris.analyze(evaluation,'product',resamples=32,seed=0)
        data = morris.inspect_design(design)
        points = np.asarray(data['points'])
        values = points[:,0]*points[:,1]
        problem = {'num_vars':3,'names':['x','y','z'],'bounds':[[-2,2],[1,3],[-5,5]]}
        expected = reference.analyze(problem,points,values,num_resamples=32,conf_level=.95,scaled=False,num_levels=6,seed=0)
        for index,row in enumerate(morris.inspect_analysis(actual,evaluation)['summary']):
            for field,key in [('mu','mu'),('mu_star','mu_star'),('sigma','sigma'),('confidence_half_width','mu_star_conf')]:
                self.assertAlmostEqual(row[field],float(expected[key][index]),delta=1e-11)

    def test_large_offset_with_unequal_parameter_effects(self):
        config = spec(trajectories=8,levels=10,parameters=[{'name':name,'lower':-1,'upper':1} for name in ('x','y','z')])
        design = morris.create_design(config)
        def unbalanced(p,seed): return {'v':1e16+172.9034*p['x']+2261290296.97*p['y']+9574043681.66*p['z']}
        evaluation = morris.evaluate(design,unbalanced,[0])
        analysis = morris.analyze(evaluation,'v',resamples=8,seed=0)
        output = morris.inspect_analysis(analysis,evaluation)
        for row in output['summary']:
            samples = [e['effect'] for e in output['effects'] if e['parameter'] == row['parameter']]
            self.assertAlmostEqual(row['mu'],math.fsum(samples)/len(samples),delta=1e-9)

    def test_replay_seed_zero_and_csv(self):
        self.assertTrue(morris.replay_design(self.design))
        self.assertTrue(morris.replay_evaluation(self.evaluation,linear))
        self.assertEqual(self.analysis,morris.analyze(self.evaluation,'value',resamples=64,seed=0))
        self.assertEqual(len(morris.design_points(self.design)),256)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(morris.design_csv(self.design))))),256)
        self.assertEqual(len(morris.sample_rows(self.evaluation)),512)
        self.assertEqual(morris.sample_rows(self.evaluation)[1]['seed'],str(2**64-1))
        self.assertEqual(len(list(csv.DictReader(io.StringIO(morris.samples_csv(self.evaluation))))),512)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(morris.effects_csv(self.analysis,self.evaluation))))),192)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(morris.indices_csv(self.analysis,self.evaluation))))),3)
        self.assertEqual(morris.describe(self.evaluation)['simulations'],512)

    def test_independent_seed_and_precision(self):
        def stochastic(p,seed): return {'v':p['x']+.01*random.Random(seed).random()}
        design = morris.create_design(spec(trajectories=16,design_seed=2**64-1))
        self.assertTrue(morris.replay_design(design))
        evaluation = morris.evaluate(design,stochastic,[1,2])
        new = morris.reevaluate_independent(evaluation,stochastic,[3,4])
        self.assertEqual(morris.inspect_evaluation(new)['seeds'],['3','4'])
        self.assertTrue(morris.replay_evaluation(evaluation,stochastic))
        with self.assertRaises(ValueError): morris.reevaluate_independent(evaluation,stochastic,[2,3])
        tiny = morris.analyze(self.evaluation,'tiny',resamples=20,seed=3)
        for item,expected in zip(morris.mu(tiny,self.evaluation),[8e-300,6e-300,0]):
            self.assertAlmostEqual(item['value']/1e-300,expected/1e-300,delta=1e-12)
        offset = morris.analyze(self.evaluation,'offset',resamples=20,seed=3)
        for item,expected in zip(morris.mu(offset,self.evaluation),[8,6,0]):
            self.assertAlmostEqual(item['value'],expected,delta=.001)

    def test_integrity_invalid_inputs_and_constant_output(self):
        before = copy.deepcopy(self.design)
        altered = copy.deepcopy(self.design)
        altered['payload']['points'][1][0] += .001
        with self.assertRaises(ValueError): morris.inspect_design(altered)
        with self.assertRaises(ValueError): morris.inspect_design(wrap(altered['payload']))
        self.assertEqual(self.design,before)
        with self.assertRaises(ValueError): morris.evaluate(self.design,linear,[1,1])
        with self.assertRaises(ValueError): morris.evaluate(self.design,lambda p,s:{'v':None},[1])
        with self.assertRaises(ValueError): morris.analyze(self.evaluation,'missing',resamples=10)
        with self.assertRaises(ValueError): morris.analyze(self.evaluation,'value',resamples=1001)
        altered = copy.deepcopy(self.analysis['payload'])
        altered['effects'][0]['effect'] += 10
        with self.assertRaises(ValueError): morris.inspect_analysis(wrap(altered),self.evaluation)
        altered = copy.deepcopy(self.analysis['payload'])
        altered['summary'][0]['mu'] += 1
        with self.assertRaisesRegex(ValueError, 'summary'):
            morris.inspect_analysis(wrap(altered),self.evaluation)
        const = morris.evaluate(morris.create_design(spec(trajectories=8)),lambda p,s:{'v':1.0},[1])
        result = morris.analyze(const,'v',resamples=16,seed=2)
        self.assertTrue(all(row['value'] == 0 for row in morris.mu_star(result,const)))

    def test_native_schelling_integration(self):
        import abmseed
        design = morris.create_design({'model':'schelling','revision':'v1','parameters':[
            {'name':'density','lower':50,'upper':80},{'name':'threshold','lower':20,'upper':60}],
            'trajectories':16,'levels':4,'design_seed':17})
        def simulator(p,seed):
            result = abmseed.Schelling(8,8,int(p['density']),int(p['threshold']),seed).step(3)
            return {'population':result['population']}
        evaluation = morris.evaluate(design,simulator,[1,2])
        result = morris.analyze(evaluation,'population',resamples=16,seed=3)
        self.assertEqual(len(morris.mu_star(result,evaluation)),2)
        self.assertTrue(morris.replay_evaluation(evaluation,simulator))
