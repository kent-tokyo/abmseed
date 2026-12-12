"""Check that experiment commands reject ambiguous JSON before doing work."""
import json
import subprocess
import sys
import unittest
import abmseed
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.calibration_score import score
from tools.experiment.rank_calibration import rank
from tools.experiment.holdout import evaluate_holdout


def commands():
    record=abmseed.create_record(8,8,80,[30,40],17,2)
    spec={'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]}
    sample=design(spec)
    run={'design':sample,'width':8,'height':8,'steps':2,'seeds':[1,2]}
    result=evaluate(run)
    scored=score(result,.5)
    ranking=rank(scored,2)
    held=evaluate_holdout(ranking,result,[3,4])
    comparison=abmseed.compare(8,8,80,[30,40],[1,2],2)
    pair={'holdout':held,'baseline_index':0,'treatment_index':1,'seed':7,'confidence':.95,'resamples':10}
    return [
        ('batch_replay',[],record,True),
        ('calibration_csv',[],scored,False),
        ('calibration_score',[],{'evaluation':result,'observed_share':.5},False),
        ('compare_records',[],record,True),
        ('comparison_csv',[],comparison,False),
        ('decision_trace',[],record,False),
        ('design_coverage',[],sample,False),
        ('evaluate_design',[],run,False),
        ('holdout',[],{'ranking':ranking,'training':result,'seeds':[3,4]},False),
        ('holdout_interval',[],pair,False),
        ('integer_coverage',[],sample,False),
        ('latin_hypercube',[],spec,False),
        ('paired_series',['--interval','1'],record,False),
        ('provenance',['create','--revision','a'*40],record,False),
        ('rank_calibration',['--limit','2'],scored,False),
        ('rank_pairs',['--limit','1'],comparison,False),
        ('rank_sensitivity',[],scored,False),
        ('record',['replay'],record,False),
        ('verify_evaluation',[],result,False),
    ]


def invoke(module,args,data):
    return subprocess.run([sys.executable,'-m','tools.experiment.'+module,*args],input=data,text=True,capture_output=True)


class StrictCLIJSON(unittest.TestCase):
    def test_each_command_accepts_valid_and_rejects_duplicate_keys(self):
        rows=commands();self.assertEqual(len(rows),19)
        for module,args,value,lines in rows:
            with self.subTest(module=module):
                valid=json.dumps(value)+'\n'
                result=invoke(module,args,valid)
                self.assertEqual(result.returncode,0,result.stderr)
                ambiguous=valid.replace('{','{"_ambiguous_":0,"_ambiguous_":1,',1)
                result=invoke(module,args,ambiguous)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('duplicate JSON key',result.stderr)
                self.assertEqual(result.stdout,'')

    def test_json_lines_errors_include_physical_line(self):
        record=abmseed.create_record(8,8,80,[30,40],17,2)
        line=json.dumps(record)
        malformed=line+'\n'+line.replace('{','{"a":1,"a":2,',1)+'\n'
        for module in ('batch_replay','compare_records'):
            with self.subTest(module=module):
                result=invoke(module,[],malformed)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('line 2',result.stderr)
                self.assertIn('duplicate JSON key',result.stderr)


if __name__ == '__main__': unittest.main()
