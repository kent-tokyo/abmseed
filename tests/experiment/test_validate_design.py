import copy
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.validate_design import validate_design


class ValidateDesign(unittest.TestCase):
    def test_invalid_serialized_designs(self):
        valid=design({'samples':3,'seed':1,'dimensions':[{'name':'x','lower':0,'upper':1}]})
        self.assertEqual(validate_design(valid), {'x':(0.0,1.0)})
        bad=copy.deepcopy(valid);bad['points'][0]['x']=1.0
        with self.assertRaises(ValueError): validate_design(bad)
        bad=copy.deepcopy(valid);bad['dimensions'].append(bad['dimensions'][0])
        with self.assertRaises(ValueError): validate_design(bad)
        bad=copy.deepcopy(valid);bad['points'][0]['x']=float('nan')
        with self.assertRaises(ValueError): validate_design(bad)


if __name__ == '__main__': unittest.main()
