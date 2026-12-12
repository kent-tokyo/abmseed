"""Regression cases for malformed experiment and calibration artifacts."""
import copy
import csv
import io
import unittest
from tools.experiment import bundle, calibration_csv, calibration_score, comparison_csv
from tools.experiment import holdout, holdout_bundle, holdout_interval, latin_hypercube
from tools.experiment import validate_design, verify_evaluation
from tools.experiment.digest import wrap
from tools.experiment.evaluate_design import evaluate
from tools.experiment.rank_calibration import rank


def make_evaluation():
    design=latin_hypercube.design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
    return evaluate({'design':design,'width':8,'height':8,'steps':2,'seeds':[1,2]})


class DesignValidation(unittest.TestCase):
    def test_01_non_object(self):
        with self.assertRaises(ValueError): validate_design.validate_design([])
    def test_02_boolean_version(self):
        d=make_evaluation()['design'];d['format_version']=True
        with self.assertRaises(ValueError): validate_design.validate_design(d)
    def test_03_axis_non_object(self):
        d=make_evaluation()['design'];d['dimensions'][0]=None
        with self.assertRaises(ValueError): validate_design.validate_design(d)
    def test_04_axis_missing_key(self):
        d=make_evaluation()['design'];del d['dimensions'][0]['upper']
        with self.assertRaises(ValueError): validate_design.validate_design(d)
    def test_05_huge_sampler_bound(self):
        with self.assertRaises(ValueError): latin_hypercube.design({'samples':1,'seed':1,'dimensions':[{'name':'x','lower':0,'upper':10**400}]})
    def test_06_huge_serialized_bound(self):
        d=make_evaluation()['design'];d['dimensions'][0]['upper']=10**400
        with self.assertRaises(ValueError): validate_design.validate_design(d)
    def test_07_huge_point(self):
        d=make_evaluation()['design'];d['points'][0]['density']=10**400
        with self.assertRaises(ValueError): validate_design.validate_design(d)


class CalibrationValidation(unittest.TestCase):
    def test_08_holdout_rejects_noncanonical_training_seed(self):
        e=make_evaluation();ranking=rank(calibration_score.score(e,.5),2)
        e['seeds'][0]='01'
        with self.assertRaises(ValueError): holdout.evaluate_holdout(ranking,e,[1,3])
    def test_09_holdout_rejects_malformed_training_seed(self):
        e=make_evaluation();ranking=rank(calibration_score.score(e,.5),2)
        e['seeds'][0]='+1'
        with self.assertRaises(ValueError): holdout.evaluate_holdout(ranking,e,[3,4])
    def test_10_interval_rejects_boolean_index(self):
        e=make_evaluation()
        with self.assertRaises(ValueError): holdout_interval.interval(e,True,0,1,.95,10)
    def test_11_interval_rejects_float_index(self):
        e=make_evaluation()
        with self.assertRaises(ValueError): holdout_interval.interval(e,1.0,0,1,.95,10)
    def test_12_score_rejects_boolean_version(self):
        e=make_evaluation();e['format_version']=True
        with self.assertRaises(ValueError): calibration_score.score(e,.5)
    def test_13_score_rejects_empty_candidates(self):
        e=make_evaluation();e['candidates']=[]
        with self.assertRaises(ValueError): calibration_score.score(e,.5)
    def test_14_score_rejects_noncanonical_seed(self):
        e=make_evaluation();e['seeds'][0]='01';e['candidates'][0]['outcomes'][0]['seed']='01'
        with self.assertRaises(ValueError): calibration_score.score(e,.5)
    def test_15_replay_rejects_boolean_version(self):
        e=make_evaluation();e['format_version']=True
        with self.assertRaises(ValueError): verify_evaluation.verify(e)
    def test_16_bundle_rejects_boolean_version(self):
        e=make_evaluation();p=bundle.create(e,.5,2)['payload'];p['format_version']=True
        with self.assertRaises(ValueError): bundle.inspect(wrap(p))
    def test_17_bundle_rejects_boolean_count(self):
        e=make_evaluation();p=bundle.create(e,.5,2)['payload'];p['scores'][0]['valid']=True
        p['evaluation']['seeds']=p['evaluation']['seeds'][:1]
        for c in p['evaluation']['candidates']: c['outcomes']=c['outcomes'][:1]
        scored=calibration_score.score(p['evaluation'],.5);p['scores']=scored['scores'];p['ranking']=rank(scored,2)
        p['scores'][0]['valid']=True
        with self.assertRaises(ValueError): bundle.inspect(wrap(p))
    def test_18_holdout_bundle_rejects_boolean_version(self):
        train=bundle.create(make_evaluation(),.5,2);p=holdout_bundle.create(train,[3,4])['payload'];p['format_version']=True
        with self.assertRaises(ValueError): holdout_bundle.check(wrap(p))
    def test_19_calibration_csv_does_not_emit_partial_rows(self):
        e=make_evaluation();s=calibration_score.score(e,.5);s['scores'][1]['parameters']={'density':0,'threshold':0}
        out=io.StringIO(newline='')
        with self.assertRaises(ValueError): calibration_csv.write(s,out)
        self.assertEqual(out.getvalue(),'')
    def test_20_comparison_csv_does_not_emit_partial_rows(self):
        import abmseed
        c=abmseed.compare(8,8,80,[30,40],[1,2],2);c['pairs'][1]['treatment']['population']+=1
        out=io.StringIO(newline='')
        with self.assertRaises(ValueError): comparison_csv.write_comparison(c,out)
        self.assertEqual(out.getvalue(),'')


if __name__ == '__main__': unittest.main()
