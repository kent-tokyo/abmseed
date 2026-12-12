import unittest
from tools.experiment.integer_coverage import coverage


class IntegerCoverage(unittest.TestCase):
    def test_quantization_collisions(self):
        design={'format_version':1,'sampler':'python-random-latin-hypercube-v1',
                'dimensions':[{'name':'density','lower':1,'upper':3},{'name':'threshold','lower':4,'upper':6}],
                'points':[{'density':1.1,'threshold':4.1},{'density':1.9,'threshold':4.9},{'density':2.1,'threshold':5.1}]}
        result=coverage(design)
        self.assertEqual((result['samples'],result['unique_parameter_pairs'],result['duplicate_pairs']),(3,2,1))
        self.assertEqual(result['pairs'][0],{'density':1,'threshold':4,'count':2})


if __name__ == '__main__': unittest.main()
