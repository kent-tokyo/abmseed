import importlib.util
import unittest
from tools.experiment import scipy_calibration as c


def loss(x):
    return (x[0]-.25)**2 + (x[1]+.4)**2


def gradient(x):
    return [2*(x[0]-.25), 2*(x[1]+.4)]


def hessian(x):
    return [[2, 0], [0, 2]]


@unittest.skipUnless(importlib.util.find_spec('scipy'), 'optional scipy is not installed')
class CalibrationMethodsTest(unittest.TestCase):
    def test_twenty_one_settings_find_known_quadratic_minimum(self):
        self.assertEqual(len(c.METHODS), 21)
        for method in c.METHODS:
            with self.subTest(method=method):
                options = {'method': method, 'max_evaluations': 2500}
                if method in c.REQUIRE_GRADIENT: options['jac'] = gradient
                if method in c.REQUIRE_HESSIAN: options['hess'] = hessian
                if method in c.RANDOMIZED: options['seed'] = 17
                if method in c.BOUNDED_LOCAL or method in c.GLOBAL and method != 'basin-hopping':
                    options['bounds'] = [(-2, 2), (-2, 2)]
                result = c.calibrate(loss, [-1, 1], **options)
                self.assertLess(result['best']['loss'], .03, (method, result['message']))
                self.assertLessEqual(len(result['history']), 2500)
                self.assertAlmostEqual(result['best']['loss'], loss(result['best']['parameters']))
                self.assertEqual(result['best']['loss'], min(row['loss'] for row in result['history']))
                if options.get('bounds'):
                    for row in result['history']:
                        self.assertTrue(all(-2 <= v <= 2 for v in row['parameters']), (method, row))

    def test_budget_and_repeatability(self):
        budget = c.calibrate(loss, [0, 0], method='Nelder-Mead', max_evaluations=3)
        self.assertEqual(len(budget['history']), 3)
        self.assertFalse(budget['success'])
        self.assertIn('budget', budget['message'].lower())
        options = dict(method='differential-evolution', bounds=[(-2,2),(-2,2)], seed=52, max_evaluations=100)
        a = c.calibrate(loss, [0,0], **options)
        b = c.calibrate(loss, [0,0], **options)
        self.assertEqual(a['history'], b['history'])
        self.assertEqual(a['best'], b['best'])

    def test_one_evaluation_budget_for_all_methods(self):
        for method in c.METHODS:
            with self.subTest(method=method):
                options = {'method': method, 'max_evaluations': 1}
                if method in c.REQUIRE_GRADIENT: options['jac'] = gradient
                if method in c.REQUIRE_HESSIAN: options['hess'] = hessian
                if method in c.RANDOMIZED: options['seed'] = 17
                if method in c.BOUNDED_LOCAL or method in c.GLOBAL and method != 'basin-hopping':
                    options['bounds'] = [(-2, 2), (-2, 2)]
                result = c.calibrate(loss, [0, 0], **options)
                self.assertEqual(len(result['history']), 1)
                self.assertFalse(result['success'])
        result = c.calibrate(loss, [0, 0], method='Nelder-Mead', max_evaluations=1)
        result['history'][0]['parameters'][0] = 1e6
        self.assertEqual(result['best']['parameters'], [0, 0])

    def test_infeasible_evaluations_are_recorded_but_not_best(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        def fake_minimize(fun, x0, **kwargs):
            fun([0.0])
            fun([-100.0])
            return SimpleNamespace(success=True, message='finished')
        with patch('scipy.optimize.minimize', fake_minimize):
            result = c.calibrate(lambda x: x[0], [0], method='Powell', bounds=[(-1, 1)])
        self.assertEqual(result['best'], {'parameters': [0.0], 'loss': 0.0})
        self.assertEqual([row['within_bounds'] for row in result['history']], [True, False])

    def test_objective_errors_are_not_silenced(self):
        def explode(_): raise RuntimeError('model failed')
        with self.assertRaisesRegex(RuntimeError, 'model failed'):
            c.calibrate(explode, [1], method='Nelder-Mead')
        with self.assertRaises(ValueError):
            c.calibrate(lambda _: float('nan'), [1], method='Nelder-Mead')
        with self.assertRaises(ValueError):
            c.calibrate(lambda _: True, [1], method='Nelder-Mead')


class CalibrationInputTest(unittest.TestCase):
    def test_invalid_configuration_fails_before_importing_scipy(self):
        cases = [
            lambda: c.calibrate(loss, [1], method='unknown'),
            lambda: c.calibrate(loss, [True], method='BFGS'),
            lambda: c.calibrate(loss, [2**53+1], method='BFGS'),
            lambda: c.calibrate(loss, [1], method='Newton-CG'),
            lambda: c.calibrate(loss, [1], method='dogleg', jac=gradient),
            lambda: c.calibrate(loss, [1], method='BFGS', bounds=[(0,2)]),
            lambda: c.calibrate(loss, [1], method='dual-annealing', bounds=[(0,2)]),
            lambda: c.calibrate(loss, [1], method='shgo-sobol'),
            lambda: c.calibrate(loss, [1], method='Powell', bounds=[(2,3)]),
            lambda: c.calibrate(loss, [1], method='Nelder-Mead', max_evaluations=0),
            lambda: c.calibrate(loss, [1], method='Nelder-Mead', jac=gradient),
        ]
        for call in cases:
            with self.subTest(call=call), self.assertRaises(ValueError): call()
