import math
import unittest
from tools.experiment.latin_hypercube import design


class LatinHypercube(unittest.TestCase):
    def test_strata_bounds_and_reproducibility(self):
        spec = {'samples': 50, 'seed': 2**64-1, 'dimensions': [
            {'name':'x', 'lower':0, 'upper':1}, {'name':'y', 'lower':-10, 'upper':10}]}
        a = design(spec)
        self.assertEqual(a, design(spec))
        self.assertNotEqual(a['points'], design(dict(spec, seed=1))['points'])
        for name, low, width in [('x', 0, 1), ('y', -10, 20)]:
            values = [p[name] for p in a['points']]
            self.assertTrue(all(low <= v < low + width for v in values))
            self.assertEqual(sorted(int((v - low) / width * 50) for v in values), list(range(50)))
        extreme = design({'samples':2, 'seed':1, 'dimensions':[{'name':'x','lower':-1e308,'upper':1e308}]})
        self.assertTrue(all(math.isfinite(p['x']) for p in extreme['points']))

    def test_invalid_specifications(self):
        axis = {'name':'x', 'lower':0, 'upper':1}
        for spec in ({'samples':0, 'seed':1, 'dimensions':[axis]},
                     {'samples':2, 'seed':True, 'dimensions':[axis]},
                     {'samples':2, 'seed':1, 'dimensions':[axis, axis]},
                     {'samples':2, 'seed':1, 'dimensions':[dict(axis, upper=float('inf'))]}):
            with self.assertRaises(ValueError): design(spec)


if __name__ == '__main__': unittest.main()
