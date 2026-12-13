import copy
import csv
import io
import json
import subprocess
import sys
import unittest

from tools.experiment import observation_dataset as d
from tools.experiment.digest import wrap


def metadata():
    return {'name':'observed','source':'https://example.org/data','description':'sample'}


def data():
    return [{'id':f'o{i}','tick':i,'metric':'temperature' if i < 4 else 'traffic',
             'value':float(i), 'weight':i+1, 'unit':'C' if i < 4 else 'cars'} for i in range(6)]


class ObservationDataset(unittest.TestCase):
    def setUp(self): self.record = d.create(metadata(), list(reversed(data())))

    def test_creation_and_queries(self):
        self.assertEqual(d.ticks(self.record), ['0','1','2','3','4','5'])
        self.assertEqual(d.metrics(self.record), ['temperature','traffic'])
        self.assertEqual(d.units(self.record), ['C','cars'])
        self.assertEqual([r['id'] for r in d.rows(self.record)], ['o0','o1','o2','o3','o4','o5'])
        stats = d.describe(self.record)
        self.assertEqual(stats['observations'], 6)
        self.assertEqual(stats['groups'][0], {'metric':'temperature','unit':'C','count':4,'mean':1.5,'minimum':0,'maximum':3})
        changed = d.rows(self.record); changed[0]['value'] = 999
        self.assertEqual(d.rows(self.record)[0]['value'], 0)
        value = copy.deepcopy(self.record['payload']); value['rows'].reverse()
        with self.assertRaisesRegex(ValueError, 'noncanonical'): d.inspect(wrap(value))
        bad = copy.deepcopy(self.record); bad['payload']['rows'][0]['value'] = 9
        with self.assertRaisesRegex(ValueError, 'digest'): d.inspect(bad)

    def test_csv_jsonl_roundtrip_and_validation(self):
        stream = io.StringIO(newline=''); d.write_csv(self.record, stream)
        result = d.read_csv(metadata(), io.StringIO(stream.getvalue(), newline=''))
        self.assertEqual(d.rows(result), d.rows(self.record))
        self.assertEqual(len(list(csv.DictReader(io.StringIO(stream.getvalue())))), 6)
        out = io.StringIO(); d.write_jsonl(self.record,out)
        self.assertEqual(len([json.loads(s) for s in out.getvalue().splitlines()]), 6)
        for text in ('id,tick,metric,value,weight,unit\na,01,x,1,1,C\n',
                     'id,tick,metric,value,weight,unit\na,1,x,1,1,C,extra\n',
                     'id,tick,metric,value,weight,unit\na,1,x,nan,1,C\n', 'wrong,header\n'):
            with self.subTest(text=text), self.assertRaises(ValueError): d.read_csv(metadata(),io.StringIO(text))

    def test_selections_and_lineage(self):
        for result, expected in [(d.select_metrics(self.record,['temperature']),4), (d.select_units(self.record,['cars']),2),
                                 (d.select_ids(self.record,['o1','o4']),2), (d.exclude_ids(self.record,['o1','o4']),4),
                                 (d.select_time(self.record,1,3),3), (d.select_value_range(self.record,2,4),3)]:
            self.assertEqual(len(d.rows(result)),expected)
            self.assertEqual(d.inspect(result)['lineage']['parents'],[self.record['digest']])
        with self.assertRaises(ValueError): d.select_ids(self.record,['missing'])
        with self.assertRaises(ValueError): d.rename_metric(self.record,'temperature','traffic')
        renamed=d.rename_metric(self.record,'traffic','count')
        self.assertEqual(d.metrics(renamed),['count','temperature'])
        self.assertEqual(len(d.rows(self.record)),6)

    def test_unit_weight_tick_and_sample(self):
        converted = d.convert_unit(self.record,'temperature','C','F',1.8,32)
        self.assertEqual([r['value'] for r in d.rows(converted)[:4]], [32,33.8,35.6,37.4])
        self.assertEqual(d.rows(converted)[0]['unit'],'F')
        with self.assertRaises(ValueError): d.convert_unit(self.record,'temperature','F','C',1)
        self.assertEqual(d.rows(d.scale_weights(self.record,2))[0]['weight'],2)
        normalized = d.normalize_weights(self.record)
        self.assertAlmostEqual(sum(r['weight'] for r in d.rows(normalized)),1)
        self.assertEqual(d.ticks(d.shift_ticks(self.record,1)),['1','2','3','4','5','6'])
        with self.assertRaises(ValueError): d.shift_ticks(self.record,-1)
        self.assertEqual(d.sample(self.record,3,17),d.sample(self.record,3,17))
        self.assertEqual(len(d.rows(d.sample(self.record,3,17))),3)
        tiny = d.create(metadata(),[{'id':'a','tick':0,'metric':'x','value':1,'weight':5e-324,'unit':''},
                                    {'id':'b','tick':1,'metric':'x','value':1,'weight':1e100,'unit':''}])
        with self.assertRaisesRegex(ValueError,'underflow'): d.normalize_weights(tiny)

    def test_time_splits_no_future_leakage(self):
        split = d.split_time(self.record,2)
        self.assertEqual(d.ticks(split['training']),['0','1','2'])
        self.assertEqual(d.ticks(split['validation']),['3','4','5'])
        folds = d.rolling_folds(self.record,[{'start':2,'end':4},{'start':4,'end':6}])
        self.assertEqual(len(folds),2)
        for fold in folds:
            self.assertLess(max(map(int,d.ticks(fold['training']))),min(map(int,d.ticks(fold['validation']))))
        with self.assertRaises(ValueError): d.rolling_folds(self.record,[{'start':2,'end':4},{'start':3,'end':6}])
        with self.assertRaises(ValueError): d.split_time(self.record,5)

    def test_merge_and_prediction_alignment(self):
        a=d.select_ids(self.record,['o0','o2']); b=d.select_ids(self.record,['o3'])
        merged=d.merge([a,b],metadata())
        self.assertEqual([r['id'] for r in d.rows(merged)],['o0','o2','o3'])
        self.assertEqual(d.inspect(merged)['lineage']['parents'],[a['digest'],b['digest']])
        with self.assertRaises(ValueError): d.merge([a,a],metadata())
        aligned=d.align_predictions(a,[{'id':'o2','value':2.5},{'id':'o0','value':.5}])
        self.assertEqual([(r['observed'],r['predicted']) for r in aligned],[(0,.5),(2,2.5)])
        self.assertIsNone(d.align_predictions(a,[{'id':'o0','value':1}],True)[1]['predicted'])
        for pred in ([{'id':'o0','value':1}], [{'id':'x','value':1}],
                     [{'id':'o0','value':1},{'id':'o0','value':2}]):
            with self.assertRaises(ValueError): d.align_predictions(a,pred)

    def test_cli_operations(self):
        args={'select_metrics':{'names':['temperature']},'select_units':{'names':['C']},
              'select_ids':{'ids':['o0']},'exclude_ids':{'ids':['o0']},'select_time':{'start':0,'end':2},
              'select_value_range':{'minimum':0,'maximum':2},'rename_metric':{'old':'temperature','new':'temp'},
              'convert_unit':{'metric':'temperature','source_unit':'C','target_unit':'F','scale':1.8,'offset':32},
              'scale_weights':{'factor':2},'shift_ticks':{'offset':1},'sample':{'count':2,'seed':1},
              'split_time':{'cutoff':2},'rolling_folds':{'windows':[{'start':2,'end':4}]},
              'merge':{'records':[self.record],'metadata':metadata()},
              'align_predictions':{'predictions':[], 'allow_missing':True}}
        for name in d._NAMES:
            request = args[name] if name == 'merge' else {'record':self.record,**args.get(name,{})}
            with self.subTest(name=name):
                p=subprocess.run([sys.executable,'-m','tools.experiment.observation_dataset',name.replace('_','-')],
                                 input=json.dumps(request),text=True,capture_output=True,check=True)
                json.loads(p.stdout)
        request={'metadata':metadata(),'rows':data()}
        p=subprocess.run([sys.executable,'-m','tools.experiment.observation_dataset','create'],
                         input=json.dumps(request),text=True,capture_output=True,check=True)
        self.assertEqual(d.rows(json.loads(p.stdout)),d.rows(self.record))
        for command in ('csv','jsonl'):
            subprocess.run([sys.executable,'-m','tools.experiment.observation_dataset',command],
                           input=json.dumps({'record':self.record}),text=True,capture_output=True,check=True)
        request={'metadata':metadata(),'csv':'id,tick,metric,value,weight,unit\na,1,x,1,1,C\n'}
        p=subprocess.run([sys.executable,'-m','tools.experiment.observation_dataset','read-csv'],
                         input=json.dumps(request),text=True,capture_output=True,check=True)
        self.assertEqual(len(d.rows(json.loads(p.stdout))),1)


if __name__ == '__main__':
    unittest.main()
