import copy
import math
import unittest
from unittest.mock import patch

import abmseed
from tools.experiment import (calibration_score, evaluate_design, holdout, holdout_diagnostics, holdout_interval,
                              latin_hypercube, morris_sensitivity, network_sir, network_snapshot,
                              paired_distribution, paired_metric_series, rank_calibration, rank_pairs,
                              sobol_sensitivity, verify_evaluation)
from tools.experiment.validation import root_mean_square


def holdout_data(count=2, change=1e-200):
    seeds=[str(i) for i in range(count)]
    def candidate(index,value):
        return {'index':index,'outcomes':[{'seed':seed,'statistics':{'same_neighbor_share':value}} for seed in seeds]}
    return {'seeds':seeds,'candidates':[candidate(0,0.0),candidate(1,change)]}


def design():
    return latin_hypercube.design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},
                                                                    {'name':'threshold','lower':20,'upper':50}]})


def training():
    return evaluate_design.evaluate({'design':design(),'width':8,'height':8,'steps':1,'seeds':[1,2]})


class StatisticalInputRegressions(unittest.TestCase):
    def test_rms_preserves_tiny_values_in_both_public_reports(self):
        data=holdout_data()
        self.assertEqual(holdout_diagnostics.report(data,0,1)['root_mean_square_difference'],1e-200)
        self.assertEqual(paired_distribution.report(data,0,1,resamples=2)['moments']['root_mean_square_difference'],1e-200)
        tiny=5e-324
        self.assertEqual(root_mean_square([tiny,tiny,tiny,tiny]),tiny)
        self.assertEqual(root_mean_square([0,0]),0)
        self.assertIsNone(root_mean_square([]))

    def test_morris_averages_do_not_overflow_when_result_is_finite(self):
        effects={'density':[1e308,1e308],'threshold':[1e308,-1e308]}
        summary=morris_sensitivity.summarize(effects)
        self.assertEqual(summary['density']['mu'],1e308)
        self.assertEqual(summary['density']['mu_star'],1e308)
        self.assertEqual(summary['threshold']['mu'],0)
        self.assertEqual(summary['threshold']['mu_star'],1e308)
        self.assertTrue(math.isfinite(summary['threshold']['sigma']))

    def test_paired_median_preserves_subnormal_midpoint(self):
        tiny=5e-324
        def replica(index,value):
            return {'seed':str(index),'samples':[{'tick':'0','metrics':{'x':value}}]}
        record=paired_metric_series.create({'model':'m','baseline_label':'a','treatment_label':'b',
                'baseline':[replica(0,0),replica(1,0)],
                'treatment':[replica(0,tiny),replica(1,2*tiny)]})
        self.assertEqual(paired_metric_series.summarize(record,0,'x')['median_difference'],2*tiny)
        self.assertEqual(paired_metric_series._midpoint(1e308,1e308),1e308)

    def test_paired_and_morris_means_preserve_tiny_cancellation_residual(self):
        values=[1e308,1e308,-1e308,-1e308,1e-100]
        def replica(index,value):
            return {'seed':str(index),'samples':[{'tick':'0','metrics':{'x':value}}]}
        record=paired_metric_series.create({'model':'m','baseline_label':'a','treatment_label':'b',
                'baseline':[replica(i,0) for i in range(len(values))],
                'treatment':[replica(i,v) for i,v in enumerate(values)]})
        result=paired_metric_series.summarize(record,0,'x')
        self.assertAlmostEqual(result['mean_difference']/2e-101,1)
        summary=morris_sensitivity.summarize({'density':values,'threshold':[0]*len(values)})
        self.assertAlmostEqual(summary['density']['mu']/2e-101,1)

    def test_sobol_detects_unrepresentable_sensitivity(self):
        with self.assertRaisesRegex(ValueError,'not representable'):
            sobol_sensitivity.estimate([0,1],[0,1],[1e308,1e308],[1e308,1e308])
        result=sobol_sensitivity.estimate([1,1],[1,1],[1,1],[1,1])
        self.assertEqual(result['variance'],0)
        self.assertIsNone(result['density']['first'])

    def test_sobol_preserves_representable_tiny_indices(self):
        result=sobol_sensitivity.estimate([0,1e-100],[0,1e-100],[1e-250,1e-100],[1,1])
        self.assertAlmostEqual(result['density']['first'] / -1e-150,1)
        self.assertAlmostEqual(result['density']['total'] / 1e-300,1)
        self.assertTrue(math.isfinite(result['threshold']['total']))

    def test_evaluate_and_verify_reject_bool_steps_and_parameters(self):
        with self.assertRaisesRegex(ValueError,'steps'):
            evaluate_design.evaluate({'design':design(),'width':8,'height':8,'steps':True,'seeds':[1]})
        recorded=training(); bad=copy.deepcopy(recorded);bad['steps']=True
        with self.assertRaisesRegex(ValueError,'steps'): verify_evaluation.verify(bad)
        # Without a design, native bindings previously accepted bool as density.
        bad=copy.deepcopy(recorded);bad.pop('design');bad['candidates'][0]['parameters']['density']=True
        for row in bad['candidates'][0]['outcomes']:
            row['statistics']=abmseed.Schelling(8,8,True,bad['candidates'][0]['parameters']['threshold'],int(row['seed'])).step(1)
        with self.assertRaisesRegex(ValueError,'percentages'): verify_evaluation.verify(bad)

    def test_holdout_rejects_bool_steps_and_both_parameter_sources(self):
        initial=training()
        ranking=rank_calibration.rank(calibration_score.score(initial,.5),2)
        bad=copy.deepcopy(initial);bad['steps']=True
        with self.assertRaisesRegex(ValueError,'steps'): holdout.evaluate_holdout(ranking,bad,[3])
        bad=copy.deepcopy(initial); bad['candidates'][0]['parameters']['density']=True
        ranking_bad=copy.deepcopy(ranking)
        for row in ranking_bad['ranked']:
            if row['index']==bad['candidates'][0]['index']: row['parameters']['density']=True
        with self.assertRaisesRegex(ValueError,'percentages'): holdout.evaluate_holdout(ranking_bad,bad,[3])
        ranking_bad=copy.deepcopy(ranking);ranking_bad['ranked'][0]['parameters']['threshold']=True
        with self.assertRaisesRegex(ValueError,'percentages'): holdout.evaluate_holdout(ranking_bad,initial,[3])

    def test_invalid_calibration_ranking_and_pair_selection(self):
        data={'scores':[{'index':0,'mean_absolute_error':1.1}],'observed_share':.5,'evaluation':{'engine_version':'0.1.0'}}
        with self.assertRaisesRegex(ValueError,'score'): rank_calibration.rank(data,1)
        data['scores'][0]['mean_absolute_error']=.2;data['observed_share']=1.1
        with self.assertRaisesRegex(ValueError,'observed'): rank_calibration.rank(data,1)
        data['observed_share']=.5
        for valid,total,error in [(0,1,.2),(1,1,None),(True,1,.2),(2,1,.2),(0,0,None)]:
            data['scores'][0].update(valid=valid,total=total,mean_absolute_error=error)
            with self.subTest(valid=valid,total=total,error=error),self.assertRaises(ValueError):
                rank_calibration.rank(data,1)
        comparison=abmseed.compare(8,8,80,[30,40],[1,2],1)
        for seed in (1.9,'01',True):
            bad=copy.deepcopy(comparison);bad['pairs'][0]['seed']=seed
            with self.subTest(seed=seed),self.assertRaises(ValueError):rank_pairs.select(bad,1)
        bad=copy.deepcopy(comparison);bad['pairs'][0]['delta']=1.1
        with self.assertRaisesRegex(ValueError,'delta'):rank_pairs.select(bad,1)
        bad=copy.deepcopy(comparison);bad['pairs'][0]['seed']='01';bad['pairs'][0]['delta']=None
        with self.assertRaises(ValueError):rank_pairs.select(bad,1)
        bad=copy.deepcopy(comparison);bad['pairs'][0]['delta']=0.5
        with self.assertRaisesRegex(ValueError,'differs'):rank_pairs.select(bad,1)
        bad=copy.deepcopy(comparison);bad['pairs'][0]['delta']=None
        with self.assertRaisesRegex(ValueError,'differs'):rank_pairs.select(bad,1)
        bad=copy.deepcopy(comparison);bad['pairs'][0]['baseline']['same_neighbor_share']=True
        with self.assertRaisesRegex(ValueError,'share'):rank_pairs.select(bad,1)

    def test_sir_comparison_normalizes_order_of_initial_state(self):
        graph=network_snapshot.create(False,5,[],[[0,1],[1,2],[2,3],[3,4]])
        template={'graph':graph,'steps':2,'transmission_ppm':500000,'recovery_ppm':500000,
                  'infected':[0,1],'initial_vaccinated':[3,4],'vaccinations':[]}
        swapped=copy.deepcopy(template);swapped['infected'].reverse();swapped['initial_vaccinated'].reverse()
        first=network_sir.batch(template,[1]);second=network_sir.batch(swapped,[1])
        self.assertEqual(network_sir.compare_batches(first,second)['mean_ever_infected_delta'],0)

    def test_bootstrap_limits_reject_before_expensive_replay(self):
        for module in (sobol_sensitivity,morris_sensitivity):
            with self.subTest(module=module.__name__),patch.object(module,'check',side_effect=AssertionError('must not replay')):
                with self.assertRaisesRegex(ValueError,'resamples'): module.bootstrap({},0,100001,.95)
        with self.assertRaisesRegex(ValueError,'sampled values'):
            holdout_interval.interval(holdout_data(101),0,1,0,.95,100000)
        def replica(seed,v):
            return {'seed':str(seed),'samples':[{'tick':'0','metrics':{'x':v}}]}
        record=paired_metric_series.create({'model':'m','baseline_label':'a','treatment_label':'b',
                'baseline':[replica(i,0) for i in range(101)],'treatment':[replica(i,1) for i in range(101)]})
        with self.assertRaisesRegex(ValueError,'sampled values'):
            paired_metric_series.bootstrap(record,0,'x',0,100000,.95)
        with patch.object(sobol_sensitivity,'check',return_value={'outputs':[{}]*101}):
            with self.assertRaisesRegex(ValueError,'sampled values'):sobol_sensitivity.bootstrap({},0,100000,.95)
        with patch.object(morris_sensitivity,'check',return_value={'effects':{'density':[1]*101,'threshold':[1]*101}}):
            with self.assertRaisesRegex(ValueError,'sampled values'):morris_sensitivity.bootstrap({},0,100000,.95)


if __name__=='__main__':unittest.main()
