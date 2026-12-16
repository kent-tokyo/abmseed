import copy
import csv
import io
import json
import math
import random
import unittest
from tools.experiment import abc_smc as abc
from tools.experiment.digest import wrap


def spec(**changes):
    base = {'parameters':[{'name':'x','lower':-1,'upper':1}],
            'observed':{'y':{'target':0,'scale':1}},
            'particles':40, 'tolerances':[.8,.3], 'seed':77, 'replicates':2}
    base.update(changes)
    return base


def model(parameters, seed):
    return {'y': parameters['x'] + random.Random(seed).uniform(-.01,.01)}


class ABCSMCTest(unittest.TestCase):
    def test_resume_and_json_replay_match_uninterrupted(self):
        initial = abc.initialize(spec())
        original = copy.deepcopy(initial)
        once = abc.advance(initial, model, 10000)
        interrupted = abc.advance(initial, model, 31)
        self.assertGreater(abc.progress(interrupted)['pending_particles'], 0)
        restored = json.loads(json.dumps(interrupted, allow_nan=False))
        resumed = abc.advance(restored, model, 10000)
        self.assertEqual(once, resumed)
        after_first = initial
        for _ in range(1000):
            if abc.progress(after_first)['completed'] >= 1: break
            after_first = abc.advance(after_first, model, 1)
        self.assertEqual(abc.progress(after_first)['completed'], 1)
        cached = abc.advance(after_first, model, 1)
        if abc.inspect(cached)['rng_state'][2] is None:
            cached = abc.advance(cached, model, 1)
        self.assertIsNotNone(abc.inspect(cached)['rng_state'][2])
        cached = json.loads(json.dumps(cached, allow_nan=False))
        self.assertEqual(abc.advance(cached, model, 10000), once)
        self.assertEqual(initial, original)
        status = abc.progress(once)
        self.assertTrue(status['complete'])
        self.assertEqual(status['completed'], 2)
        self.assertEqual(abc.advance(once, model, 100), once)
        self.assertEqual(status['simulations'] % 2, 0)
        for pop in abc.inspect(once)['populations']:
            self.assertEqual(len(pop['particles']), 40)
            self.assertAlmostEqual(sum(p['weight'] for p in pop['particles']), 1)
            self.assertTrue(all(p['distance'] <= pop['tolerance'] for p in pop['particles']))
            self.assertTrue(all(len(p['seeds']) == 2 for p in pop['particles']))

    def test_weighted_gaussian_mixture_against_independent_formula(self):
        record = abc.advance(abc.initialize(spec()), model, 10000)
        previous, current = [p['particles'] for p in abc.inspect(record)['populations']]
        mean = sum(p['weight']*p['parameters'][0] for p in previous)
        sd = max(math.sqrt(2*sum(p['weight']*(p['parameters'][0]-mean)**2 for p in previous)), 2e-6)
        inverse = []
        for particle in current:
            x = particle['parameters'][0]
            density = sum(p['weight']*math.exp(-.5*((x-p['parameters'][0])/sd)**2)/(sd*math.sqrt(2*math.pi)) for p in previous)
            inverse.append(1/density)
        total = sum(inverse)
        for particle, weight in zip(current, inverse):
            self.assertAlmostEqual(particle['weight'], weight/total, places=13)
        for p in previous: self.assertAlmostEqual(p['weight'], 1/40)

    def test_analytic_uniform_posterior(self):
        def deterministic(parameters, seed): return {'y':parameters['x']}
        s = spec(particles=160, replicates=1, tolerances=[.8,.3], seed=8)
        result = abc.advance(abc.initialize(s), deterministic, 10000)
        self.assertTrue(abc.progress(result)['complete'])
        summary = abc.posterior_summary(result, 1, 'x', confidence=.9)
        self.assertLess(abs(summary['mean']), .08)
        self.assertAlmostEqual(summary['stddev']**2, .3**2/3, delta=.012)
        self.assertTrue(-.3 <= summary['lower'] < summary['upper'] <= .3)
        self.assertTrue(1 <= summary['effective_sample_size'] <= 160.000000001)
        diagnostics = abc.population_diagnostics(result, 1)
        self.assertEqual(diagnostics['particles'], 160)
        self.assertAlmostEqual(diagnostics['acceptance_rate'], 160 / diagnostics['attempts'])
        covariance = abc.posterior_covariance(result, 1)
        self.assertEqual(covariance['parameters'], ['x'])
        self.assertAlmostEqual(covariance['matrix'][0][0], summary['stddev']**2)
        self.assertAlmostEqual(abc.posterior_correlation(result, 1)['matrix'][0][0], 1)
        histogram = abc.posterior_histogram(result, 1, 'x', 10)
        self.assertEqual(sum(histogram['counts']), 160)
        self.assertAlmostEqual(sum(histogram['weights']), 1)
        self.assertEqual(abc.posterior_probability(result, 1, 'x', -1, 1), 1)
        self.assertEqual(abc.posterior_probability(result, 1, 'x', .5, 1), 0)
        self.assertAlmostEqual(abc.posterior_expectation(result, 1, lambda p:p['x']), summary['mean'])
        particles = abc.inspect(result)['populations'][1]['particles']
        expected_kde = sum(p['weight']*math.exp(-.5*(p['parameters'][0]/.1)**2) for p in particles)/(.1*math.sqrt(2*math.pi))
        self.assertAlmostEqual(abc.posterior_kde(result, 1, 'x', [0], .1)['density'][0], expected_kde)
        with self.assertRaises(ValueError): abc.posterior_kde(result, 1, 'x', [0], 0)
        with self.assertRaises(ValueError): abc.posterior_histogram(result, 1, 'x', 0)
        with self.assertRaises(ValueError): abc.posterior_probability(result, 1, 'x', 1, 0)
        self.assertLessEqual(abc.posterior_quantile(result,1,'x',0), abc.posterior_quantile(result,1,'x',1))
        rows = list(csv.DictReader(io.StringIO(abc.particles_csv(result,1))))
        self.assertEqual(len(rows),160)
        self.assertIn('parameter:x', rows[0])
        self.assertEqual(len(json.loads(rows[0]['seeds'])), 1)
        draws = abc.posterior_resample(result, 1, 20, 2**64-1)
        self.assertEqual(draws, abc.posterior_resample(result, 1, 20, str(2**64-1)))
        self.assertEqual(abc.posterior_resample(result, 1, 0, 0), [])
        draws[0]['parameters'][0] = 123
        self.assertNotEqual(abc.posterior_resample(result, 1, 1, 2**64-1)[0]['parameters'][0], 123)
        with self.assertRaises(ValueError): abc.posterior_resample(result, 1, 10001, 0)
        with self.assertRaises(ValueError): abc.posterior_resample(result, 1, 1, True)

    def test_seeded_posterior_prediction_and_source_integrity(self):
        source = abc.advance(abc.initialize(spec()), model, 10000)
        a = abc.posterior_predictive(source, 1, model, 12, 91)
        b = abc.posterior_predictive(source, 1, model, 12, 91)
        self.assertEqual(a, b)
        result = abc.inspect_predictive(a, source)
        self.assertEqual(len(result['draws']), 12)
        summary = abc.posterior_predictive_summary(a, source, 'y', .8)
        self.assertEqual(summary['count'], 12)
        self.assertEqual(summary['observed'], 0)
        self.assertAlmostEqual(summary['mean'], sum(row['summaries']['y'] for row in result['draws'])/12)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(abc.posterior_predictive_csv(a, source))))), 12)
        with self.assertRaises(ValueError): abc.posterior_predictive_summary(a, source, 'missing')
        for row in result['draws']:
            self.assertEqual(model(dict(row['parameters']), int(row['seed'])), row['summaries'])
        changed = copy.deepcopy(result)
        changed['draws'][0]['parameters']['x'] += .01
        with self.assertRaises(ValueError): abc.inspect_predictive(wrap(changed), source)
        other = abc.initialize(spec(seed=78))
        with self.assertRaises(ValueError): abc.inspect_predictive(a, other)
        with self.assertRaises(ValueError): abc.posterior_predictive(source, 0, model, 0, 0)
        with self.assertRaises(ValueError): abc.posterior_predictive(source, 0, lambda p,s:{}, 1, 0)

    def test_native_schelling_integration(self):
        import abmseed
        def schelling(parameters, seed):
            stats = abmseed.Schelling(8, 8, 70, int(parameters['threshold']), seed).step(5)
            return {'share': stats['same_neighbor_share']}
        config = spec(parameters=[{'name':'threshold','lower':20,'upper':60}],
                      observed={'share':{'target':.7,'scale':1}}, particles=12,
                      tolerances=[.3,.2], replicates=2)
        result = abc.advance(abc.initialize(config), schelling, 2000)
        self.assertTrue(abc.progress(result)['complete'])
        draws = abc.posterior_predictive(result, 1, schelling, 3, 17)
        self.assertEqual(len(abc.inspect_predictive(draws, result)['draws']), 3)

    def test_multi_parameter_and_summary_distance(self):
        s = spec(parameters=[{'name':'x','lower':-1,'upper':1},{'name':'y','lower':-1,'upper':1}],
                 observed={'a':{'target':0,'scale':2},'b':{'target':0,'scale':.5}},
                 particles=15, tolerances=[3], replicates=1)
        def multi(p, seed): return {'a':p['x'],'b':p['y']}
        result = abc.advance(abc.initialize(s), multi, 2000)
        self.assertTrue(abc.progress(result)['complete'])
        for p in abc.inspect(result)['populations'][0]['particles']:
            self.assertAlmostEqual(p['distance'], math.hypot(p['parameters'][0]/2,p['parameters'][1]/.5))
        covariance = abc.posterior_covariance(result, 0)
        self.assertEqual(covariance['parameters'], ['x','y'])
        self.assertEqual(covariance['matrix'][0][1], covariance['matrix'][1][0])
        self.assertGreaterEqual(covariance['matrix'][0][0], 0)
        self.assertGreaterEqual(covariance['matrix'][1][1], 0)
        correlation = abc.posterior_correlation(result, 0)['matrix']
        self.assertAlmostEqual(correlation[0][0], 1)
        self.assertAlmostEqual(correlation[1][1], 1)
        self.assertEqual(correlation[0][1], correlation[1][0])

    def test_budget_and_simulator_errors(self):
        initial = abc.initialize(spec())
        self.assertEqual(abc.advance(initial, model, 0), initial)
        partial = abc.advance(initial, model, 2)
        self.assertEqual(abc.progress(partial)['attempts'], 2)
        with self.assertRaises(ValueError): abc.advance(initial, lambda p,s:{'wrong':0}, 1)
        with self.assertRaises(ValueError): abc.advance(initial, lambda p,s:{'y':float('nan')}, 1)
        def broken(p, s): raise RuntimeError('simulation failed')
        with self.assertRaisesRegex(RuntimeError, 'simulation failed'): abc.advance(initial, broken, 1)
        self.assertEqual(abc.progress(initial)['attempts'], 0)
        with self.assertRaises(ValueError): abc.advance(initial, model, -1)
        with self.assertRaises(ValueError): abc.posterior_summary(initial, 0, 'x')

    def test_zero_acceptance_resumes_and_preserves_simulation_seeds(self):
        s = spec(tolerances=[0], replicates=3, particles=5)
        seen = []
        def no_match(parameters, seed):
            seen.append(seed)
            parameters['x'] = 42
            return {'y':1}
        initial = abc.initialize(s)
        partial = abc.advance(initial, no_match, 9)
        self.assertEqual(abc.progress(partial)['attempts'], 9)
        self.assertEqual(abc.progress(partial)['pending_particles'], 0)
        self.assertEqual(abc.progress(partial)['simulations'], 27)
        restored = json.loads(json.dumps(partial))
        continued = abc.advance(restored, no_match, 3)
        self.assertEqual(abc.progress(continued)['attempts'], 12)
        self.assertEqual(abc.progress(continued)['simulations'], 36)
        self.assertEqual(len(seen), 36)
        self.assertTrue(all(type(seed) is int and 0 <= seed < 2**64 for seed in seen))

    def test_integrity_and_invariants(self):
        initial = abc.initialize(spec())
        tampered = copy.deepcopy(initial)
        tampered['payload']['attempts'] = 2
        with self.assertRaises(ValueError): abc.inspect(tampered)
        payload = copy.deepcopy(initial['payload'])
        payload['attempts'] = 1
        with self.assertRaises(ValueError): abc.inspect(wrap(payload))
        complete = abc.advance(initial, model, 10000)
        altered = copy.deepcopy(complete['payload'])
        altered['populations'][0]['particles'][0]['weight'] += .01
        altered['populations'][0]['particles'][1]['weight'] -= .01
        with self.assertRaises(ValueError): abc.inspect(wrap(altered))
        payload = copy.deepcopy(initial['payload'])
        payload['rng_state'][1][-1] = 999
        with self.assertRaises(ValueError): abc.inspect(wrap(payload))
        payload = copy.deepcopy(initial['payload'])
        payload['runtime']['python'] = 'other'
        with self.assertRaisesRegex(ValueError, 'runtime'): abc.advance(wrap(payload), model, 1)
        detached = abc.inspect(initial)
        detached['spec']['parameters'][0]['lower'] = 0
        self.assertEqual(abc.inspect(initial)['spec']['parameters'][0]['lower'], -1)

    def test_invalid_configurations(self):
        cases = [spec(particles=True), spec(particles=1), spec(seed='01'), spec(replicates=0),
                 spec(tolerances=[.1,.2]), spec(tolerances=[float('inf')]),
                 spec(parameters=[{'name':'x','lower':1,'upper':1}]),
                 spec(parameters=[{'name':'x','lower':0,'upper':1},{'name':'x','lower':0,'upper':1}]),
                 spec(observed={'y':{'target':0,'scale':0}}), spec(observed={1:{'target':0,'scale':1}})]
        for config in cases:
            with self.subTest(config=config), self.assertRaises(ValueError): abc.initialize(config)
