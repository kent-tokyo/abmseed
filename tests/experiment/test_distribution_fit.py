import copy
import importlib.util
import math
import unittest
from tools.experiment import distribution_fit as fit
from tools.experiment.digest import wrap


class InputTest(unittest.TestCase):
    def test_validation_before_optional_dependencies(self):
        for case in (lambda: fit.fit('not-a-family', [1,2,3]),
                     lambda: fit.fit('norm', [1,1,1]),
                     lambda: fit.fit('norm', [1,2,3], fixed_scale=0),
                     lambda: fit.fit('norm', [1,2,True]),
                     lambda: fit.fit('norm', [1,2,2**53+1]),
                     lambda: fit.fit('norm', [1,2,float('nan')])):
            with self.subTest(case=case), self.assertRaises(ValueError): case()


@unittest.skipUnless(importlib.util.find_spec('scipy'), 'optional scipy is not installed')
class DistributionFitTest(unittest.TestCase):
    def test_all_twenty_families(self):
        import numpy as np
        from scipy import stats
        cases = {
            'norm': ((), {}), 'expon': ((), {'fixed_location': 0}),
            'gamma': ((2,), {'fixed_location': 0}), 'beta': ((2,4), {'fixed_location':0,'fixed_scale':1}),
            'lognorm': ((.4,), {'fixed_location':0}), 'weibull_min': ((1.7,), {'fixed_location':0}),
            'weibull_max': ((1.7,), {'fixed_location':0}), 'rayleigh': ((), {'fixed_location':0}),
            'logistic': ((), {}), 'laplace': ((), {}), 'cauchy': ((), {}), 't': ((5,), {}),
            'gumbel_r': ((), {}), 'gumbel_l': ((), {}), 'uniform': ((), {}),
            'triang': ((.4,), {'fixed_location':0,'fixed_scale':1}),
            'pareto': ((3,), {'fixed_location':0}), 'invgauss': ((.7,), {'fixed_location':0}),
            'fisk': ((3,), {'fixed_location':0}), 'genextreme': ((.1,), {})}
        self.assertEqual(set(cases), set(fit.FAMILIES))
        for name, (shape, options) in cases.items():
            with self.subTest(family=name):
                data = getattr(stats, name).rvs(*shape, size=400, random_state=np.random.RandomState(42)).tolist()
                record = fit.fit(name, data, **options)
                info = fit.inspect(record)
                self.assertEqual(info['family'], name)
                self.assertEqual(info['observations'], 400)
                self.assertTrue(math.isfinite(info['aic']))
                quantiles = fit.quantiles(record, [.1,.5,.9])
                self.assertTrue(all(a < b for a,b in zip(quantiles, quantiles[1:])))
                for actual, target in zip(fit.cdf(record, quantiles), [.1,.5,.9]):
                    self.assertAlmostEqual(actual, target, places=7)
                self.assertTrue(all(value >= 0 for value in fit.density(record, quantiles)))
                score = fit.holdout_log_likelihood(record, data[:10])
                self.assertEqual(score['count'], 10)
                self.assertTrue(math.isfinite(score['log_likelihood']))

    def test_normal_known_solution_and_model_ranking(self):
        data = [-2, -1, 0, 1, 2]
        normal = fit.fit('norm', data)
        import json
        normal = json.loads(json.dumps(normal, allow_nan=False))
        payload = fit.inspect(normal)
        self.assertAlmostEqual(payload['parameters'][0], 0)
        self.assertAlmostEqual(payload['parameters'][1], math.sqrt(2))
        logistic = fit.fit('logistic', data)
        ranking = fit.rank([normal, logistic])
        self.assertEqual(sorted(row['index'] for row in ranking), [0,1])
        self.assertLessEqual(ranking[0]['value'], ranking[1]['value'])
        different = fit.fit('norm', list(reversed(data)))
        with self.assertRaises(ValueError): fit.rank([normal, different])
        self.assertEqual(fit.rank([normal, normal])[0]['index'], 0)

    def test_tampering_and_bounds(self):
        record = fit.fit('norm', [-2, -1, 0, 1, 2])
        inspected = fit.inspect(record)
        inspected['parameters'][0] = 999
        fit.inspect(record)
        modified = copy.deepcopy(record)
        modified['payload']['parameters'][0] = 999
        with self.assertRaises(ValueError): fit.inspect(modified)
        invalid = copy.deepcopy(record['payload'])
        invalid['aic'] += 1
        with self.assertRaises(ValueError): fit.inspect(wrap(invalid))
        with self.assertRaises(ValueError): fit.quantiles(record, [0])
        with self.assertRaises(ValueError): fit.quantiles(record, [1])
        with self.assertRaises(ValueError): fit.cdf(record, [float('nan')])
        with self.assertRaises(ValueError): fit.rank([record], 'not-a-criterion')
