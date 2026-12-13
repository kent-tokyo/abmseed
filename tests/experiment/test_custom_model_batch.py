import copy
import csv
import io
import json
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import custom_model_batch as b
from tools.experiment import paired_metric_series as paired
from tools.experiment.digest import wrap


class Counter:
    def __init__(self, parameters, seed):
        self.value = seed
        self.increment = parameters['increment']
        parameters['increment'] = -999  # factory cannot mutate the recorded specification
    def step(self):
        self.value += self.increment
    def metrics(self):
        return {'value': self.value, 'nullable': None if self.value == 3 else self.value}


def spec():
    return {'model':'counter', 'revision':'v1', 'candidates':[{'id':'a','parameters':{'increment':1}},
            {'id':'b','parameters':{'increment':2}}], 'seeds':[1,2], 'ticks':[0,1,2]}


class CustomBatch(unittest.TestCase):
    def setUp(self):
        self.record = b.run(Counter, spec())

    def test_run_replay_and_inspection(self):
        self.assertTrue(b.replay(Counter, self.record))
        self.assertEqual(b.seeds(self.record), ['1','2'])
        self.assertEqual(b.ticks(self.record), ['0','1','2'])
        self.assertEqual(b.metric_names(self.record), ['nullable','value'])
        self.assertEqual(b.candidates(self.record)[0]['parameters'], {'increment':1})
        self.assertEqual(b.sample(self.record, 'a', 1, 2)['metrics']['value'], 3)
        self.assertEqual(len(b.replicas(self.record, 'b')), 2)
        self.assertEqual(len(b.observations(self.record, 'a', 'value')), 6)
        altered = copy.deepcopy(self.record['payload'])
        altered['results'][0]['replicas'][0]['samples'][0]['metrics']['value'] = 99.0
        with self.assertRaisesRegex(ValueError, 'replay'):
            b.replay(Counter, wrap(altered))
        altered = copy.deepcopy(self.record)
        altered['payload']['specification']['model'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'digest'):
            b.inspect(altered)

    def test_paired_and_summary_operations(self):
        result = b.to_paired(self.record, 'a', 'b')
        self.assertEqual(paired.inspect(result)['model'], 'counter')
        self.assertEqual([x['value'] for x in b.mean_series(self.record,'a','value')], [1.5,2.5,3.5])
        self.assertEqual([x['value'] for x in b.median_series(self.record,'a','value')], [1.5,2.5,3.5])
        self.assertEqual([x['value'] for x in b.min_series(self.record,'a','value')], [1,2,3])
        self.assertEqual([x['value'] for x in b.max_series(self.record,'a','value')], [2,3,4])
        self.assertAlmostEqual(b.stddev_series(self.record,'a','value')[0]['value'], 2**-.5)
        self.assertEqual(b.variance_series(self.record,'a','value')[0]['value'], .5)
        self.assertAlmostEqual(b.standard_error_series(self.record,'a','value')[0]['value'], .5)
        self.assertEqual(b.range_series(self.record,'a','value')[0]['value'], 1)
        self.assertEqual(b.quantile_series(self.record,'a','value',.25)[0]['value'], 1.25)
        self.assertEqual(b.missing_series(self.record,'a','nullable')[-1], {'tick':'2','valid':1,'missing':1})
        self.assertEqual([x['value'] for x in b.final_values(self.record,'a','value')], [3,4])
        self.assertEqual([x['candidate'] for x in b.rank_final(self.record,'value')], ['a','b'])
        self.assertEqual([x['candidate'] for x in b.rank_final(self.record,'value',True)], ['b','a'])
        self.assertEqual([x['difference'] for x in b.compare_final(self.record,'a','b','value')], [2,2])
        self.assertIsNone(b.rank_final(self.record,'nullable')[-1]['mean'])

    def test_csv_jsonl(self):
        output = io.StringIO()
        b.write_csv(self.record, output)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output.getvalue())))), 24)
        output = io.StringIO()
        b.write_jsonl(self.record, output)
        self.assertEqual(len([json.loads(line) for line in output.getvalue().splitlines()]), 12)

    def test_native_schelling_model(self):
        class Schelling:
            def __init__(self, parameters, seed):
                self.model = abmseed.Schelling(8, 8, 80, parameters['threshold'], seed)
                self.state = self.model.step(0)
            def step(self):
                self.state = self.model.step(1)
            def metrics(self):
                return {'share': self.state['same_neighbor_share']}
        request = {'model':'schelling', 'revision':'v1', 'candidates':[{'id':'low','parameters':{'threshold':30}},
                   {'id':'high','parameters':{'threshold':40}}], 'seeds':[0,1], 'ticks':[0,2]}
        record = b.run(Schelling, request)
        self.assertTrue(b.replay(Schelling, record))
        self.assertEqual(len(paired.inspect(b.to_paired(record,'low','high'))['records']), 2)

    def test_reject_invalid_specs_and_model_outputs(self):
        for key, val in [('seeds', [1,1]), ('ticks', [0,0]), ('ticks',[1_000_001]),
                         ('candidates', []), ('model','bad name')]:
            bad = spec(); bad[key] = val
            with self.subTest(key=key), self.assertRaises(ValueError):
                b.run(Counter, bad)
        for method in (lambda: b.sample(self.record,'a',99,0), lambda: b.to_paired(self.record,'a','a'),
                       lambda: b.quantile_series(self.record,'a','value',float('nan')),
                       lambda: b.quantile_series(self.record,'a','value',10**400),
                       lambda: b.mean_series(self.record,'a','unknown')):
            with self.assertRaises(ValueError): method()
        class Bad(Counter):
            def metrics(self): return {'value': float('nan')}
        with self.assertRaises(ValueError): b.run(Bad, spec())
        class Changing(Counter):
            def metrics(self): return {'a': 1} if self.value < 2 else {'b': 1}
        with self.assertRaisesRegex(ValueError, 'names differ'): b.run(Changing, spec())

    def test_all_analysis_cli_operations(self):
        args = {'replicas': {'candidate':'a'}, 'sample': {'candidate':'a','seed':1,'tick':0},
                'to_paired': {'baseline':'a','treatment':'b'},
                'rank_final': {'metric':'value'}, 'compare_final': {'baseline':'a','treatment':'b','metric':'value'}}
        for name in ('observations', 'mean_series', 'median_series', 'min_series', 'max_series', 'stddev_series',
                     'variance_series', 'standard_error_series', 'range_series', 'missing_series', 'final_values'):
            args[name] = {'candidate':'a','metric':'value'}
        args['quantile_series'] = {'candidate':'a','metric':'value','probability':.5}
        for name in b._NAMES:
            request = {'record':self.record, **args.get(name,{})}
            with self.subTest(name=name):
                p = subprocess.run([sys.executable,'-m','tools.experiment.custom_model_batch',name.replace('_','-')],
                                   input=json.dumps(request),text=True,capture_output=True,check=True)
                json.loads(p.stdout)
        for name in ('csv','jsonl'):
            subprocess.run([sys.executable,'-m','tools.experiment.custom_model_batch',name],
                           input=json.dumps({'record':self.record}),text=True,capture_output=True,check=True)


if __name__ == '__main__':
    unittest.main()
