import math
import statistics
import unittest
from tools.experiment.agent_distributions import PARAMETERS, sample


class DistributionTests(unittest.TestCase):
    def test_twenty_distributions_and_expected_means(self):
        cases = {
            'uniform': ({'low': 1, 'high': 3}, 2, .04),
            'discrete_uniform': ({'low': 1, 'high': 3}, 2, .04),
            'bernoulli': ({'p': .3}, .3, .02),
            'binomial': ({'trials': 10, 'p': .3}, 3, .06),
            'geometric': ({'p': .5}, 2, .06),
            'poisson': ({'rate': 4}, 4, .08),
            'exponential': ({'rate': 2}, .5, .02),
            'gamma': ({'shape': 2, 'scale': 3}, 6, .13),
            'beta': ({'alpha': 2, 'beta': 3}, .4, .01),
            'normal': ({'mean': 2, 'stddev': 3}, 2, .1),
            'lognormal': ({'mean': 0, 'stddev': .5}, math.exp(.125), .04),
            'triangular': ({'low': 0, 'mode': 1, 'high': 2}, 1, .03),
            'weibull': ({'shape': 2, 'scale': 3}, 3 * math.gamma(1.5), .08),
            'pareto': ({'shape': 4, 'scale': 3}, 4, .09),
            'von_mises': ({'mu': 0, 'kappa': 0}, math.pi, .08),
            'logistic': ({'location': 1, 'scale': 2}, 1, .13),
            'laplace': ({'location': 1, 'scale': 2}, 1, .12),
            'gumbel': ({'location': 1, 'scale': 2}, 1 + 2*.5772156649015329, .1),
            'rayleigh': ({'scale': 2}, math.sqrt(2*math.pi), .07),
        }
        self.assertEqual(set(cases) | {'cauchy'}, set(PARAMETERS))
        for name, (params, expected, tolerance) in cases.items():
            with self.subTest(name=name):
                data = sample(name, 20000, 123, **params)
                self.assertLess(abs(statistics.fmean(data) - expected), tolerance)
                self.assertEqual(data[:10], sample(name, 10, 123, **params))
        data = sample('cauchy', 20000, 123, location=2, scale=3)
        self.assertLess(abs(statistics.median(data)-2), .15)
        self.assertEqual(data[:10], sample('cauchy', 10, 123, location=2, scale=3))

    def test_support_and_degenerate_parameters(self):
        for family, params, predicate in [
            ('uniform', {'low': -1, 'high': 2}, lambda x: -1 <= x <= 2),
            ('discrete_uniform', {'low': -2, 'high': 1}, lambda x: type(x) is int and -2 <= x <= 1),
            ('beta', {'alpha': 2, 'beta': 3}, lambda x: 0 <= x <= 1),
            ('geometric', {'p': .1}, lambda x: type(x) is int and x >= 1),
            ('poisson', {'rate': 2}, lambda x: type(x) is int and x >= 0),
            ('von_mises', {'mu': 3, 'kappa': 4}, lambda x: 0 <= x <= 2*math.pi),
        ]:
            with self.subTest(family=family): self.assertTrue(all(map(predicate, sample(family, 1000, 8, **params))))
        self.assertEqual(sample('poisson', 4, 9, rate=1e-100), [0]*4)
        self.assertEqual(sample('poisson', 4, 9, rate=0), [0]*4)
        self.assertEqual(sample('discrete_uniform', 4, 9, low=2, high=2), [2]*4)
        self.assertEqual(sample('bernoulli', 4, 9, p=0), [0]*4)
        self.assertEqual(sample('bernoulli', 4, 9, p=1), [1]*4)
        self.assertEqual(sample('geometric', 4, 9, p=1), [1]*4)
        self.assertEqual(sample('normal', 4, 9, mean=7, stddev=0), [7]*4)
        self.assertEqual(sample('binomial', 4, 9, trials=0, p=.5), [0]*4)

    def test_invalid_and_budget(self):
        invalid = [lambda: sample('missing', 1, 0), lambda: sample('normal', True, 0, mean=0, stddev=1),
                   lambda: sample('normal', 1, -1, mean=0, stddev=1),
                   lambda: sample('normal', 1, 0, mean=0, stddev=float('nan')),
                   lambda: sample('normal', 1, 0, mean=0, stddev=-1),
                   lambda: sample('uniform', 1, 0, low=2, high=1),
                   lambda: sample('triangular', 1, 0, low=0, mode=3, high=1),
                   lambda: sample('geometric', 1, 0, p=0),
                   lambda: sample('poisson', 1, 0, rate=101),
                   lambda: sample('binomial', 1000, 0, trials=5001, p=.5),
                   lambda: sample('beta', 1, 0, alpha=0, beta=1),
                   lambda: sample('discrete_uniform', 1, 0, low=0.1, high=2),
                   lambda: sample('normal', 1, 0, mean=0),
                   lambda: sample('lognormal', 1, 0, mean=1000, stddev=0)]
        for call in invalid:
            with self.subTest(call=call):
                with self.assertRaises(ValueError): call()
