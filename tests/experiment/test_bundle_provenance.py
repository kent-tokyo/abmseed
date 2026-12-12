import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create
from tools.experiment.bundle_provenance import attach, inspect_provenance


class BundleProvenance(unittest.TestCase):
    def test_revision_and_dirty(self):
        d=design({'samples':1,'seed':1,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':1,'seeds':[1]})
        bundle=create(ev,.5,1)
        item=inspect_provenance(attach(bundle,'A'*40,True))
        self.assertEqual((item['revision'],item['dirty']),('a'*40,True))
        for rev, dirty in [('abc',False), ('z'*40,False), ('a'*40,1)]:
            with self.assertRaises(ValueError): attach(bundle,rev,dirty)


if __name__ == '__main__': unittest.main()
