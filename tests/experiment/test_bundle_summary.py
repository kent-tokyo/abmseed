import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create
from tools.experiment.bundle_summary import summarize


class BundleSummary(unittest.TestCase):
    def test_counts_and_order(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        bundle=create(ev,.5,2)
        summary=summarize(bundle)
        self.assertEqual((summary['candidate_count'],summary['valid_scores'],summary['seed_count']),(2,2,2))
        self.assertEqual(summary['ranked_indices'],[r['index'] for r in bundle['payload']['ranking']['ranked']])
        bundle['digest']='0'*64
        with self.assertRaises(ValueError): summarize(bundle)


if __name__ == '__main__': unittest.main()
