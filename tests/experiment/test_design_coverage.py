import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.design_coverage import coverage


class Coverage(unittest.TestCase):
    def test_strata_and_duplicate(self):
        d=design({'samples':10,'seed':4,'dimensions':[{'name':'x','lower':0,'upper':1}]})
        self.assertEqual(coverage(d)['dimensions']['x']['missing'],0)
        bad=copy.deepcopy(d); bad['points'][1]=bad['points'][0]
        report=coverage(bad)
        self.assertEqual(report['duplicate_points'],1)
        self.assertEqual(report['dimensions']['x']['missing'],1)
        tiny={'format_version':1,'sampler':'python-random-latin-hypercube-v1','dimensions':[{'name':'x','lower':5e-324,'upper':1e-323}],'points':[{'x':5e-324}]}
        self.assertEqual(coverage(tiny)['dimensions']['x']['occupied'], 1)


if __name__ == '__main__': unittest.main()
