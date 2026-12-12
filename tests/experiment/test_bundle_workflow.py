import json
import subprocess
import sys
import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate


def run(module, data, *args):
    return subprocess.check_output([sys.executable,'-m','tools.experiment.'+module,*args], input=json.dumps(data), text=True)


class BundleWorkflow(unittest.TestCase):
    def test_create_verify_export_and_holdout(self):
        d=design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1,2]})
        bundle=json.loads(run('bundle',{'evaluation':ev,'observed_share':.5,'limit':2},'create'))
        self.assertEqual(json.loads(run('verify_bundle',bundle))['outcomes'],4)
        self.assertEqual(json.loads(run('bundle_summary',bundle))['candidate_count'],2)
        self.assertIn('Candidate scores',run('bundle_html',bundle))
        self.assertEqual(len(run('bundle_csv',bundle).splitlines()),3)
        held=json.loads(run('holdout_bundle',{'training_bundle':bundle,'seeds':[3,4]},'create'))
        self.assertEqual(json.loads(run('holdout_bundle',held,'check'))['holdout']['seeds'],['3','4'])


if __name__ == '__main__': unittest.main()
