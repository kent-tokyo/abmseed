import copy
import csv
import io
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create
from tools.experiment.bundle_csv import export


class BundleCSV(unittest.TestCase):
    def test_export_and_tampering(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        bundle=create(ev,.5,2)
        rows=list(csv.DictReader(io.StringIO(export(bundle))))
        self.assertEqual([r['index'] for r in rows],['0','1'])
        bad=copy.deepcopy(bundle);bad['payload']['limit']=1
        with self.assertRaises(ValueError): export(bad)


if __name__ == '__main__': unittest.main()
