import copy
import csv
import importlib.util
import io
import unittest
from tools.experiment import research_tables as tables, network_snapshot as ns
from tools.experiment import custom_model_batch as custom, paired_metric_series as paired, latin_hypercube


class Counter:
    def __init__(self, parameters, seed):
        self.increment = parameters['increment']
        self.value = 0
    def step(self): self.value += self.increment
    def metrics(self): return {'value': self.value, 'nullable': None}


def fixtures():
    seed = 2**64 - 1
    model = custom.run(Counter, {'model':'counter', 'revision':'v1',
        'candidates':[{'id':'a','parameters':{'increment':1}}, {'id':'b','parameters':{'increment':2}}],
        'seeds':[seed], 'ticks':[0,1]})
    graph = ns.create(True, 4, [1], [[0,2],[2,3]])
    design = latin_hypercube.design({'samples':2,'seed':3,'dimensions':[{'name':'x','lower':0,'upper':1}]})
    return {'network_nodes':graph, 'network_edges':graph, 'design_points':design,
            'custom_metrics':model, 'paired_metrics':custom.to_paired(model, 'a', 'b')}


class TableTests(unittest.TestCase):
    def setUp(self): self.records = fixtures()

    def test_five_views_and_csv(self):
        expected_counts = {'network_nodes':4, 'network_edges':2, 'design_points':2, 'custom_metrics':8, 'paired_metrics':4}
        for view, record in self.records.items():
            with self.subTest(view=view):
                original = copy.deepcopy(record)
                data = tables.rows(record, view)
                self.assertEqual(len(data), expected_counts[view])
                self.assertEqual(list(data[0]), [name for name, _ in tables.SCHEMAS[view]])
                parsed = list(csv.DictReader(io.StringIO(tables.to_csv(record, view))))
                self.assertEqual(len(parsed), len(data))
                for row, item in zip(parsed, data):
                    self.assertEqual(row, {key: '' if value is None else str(value) for key, value in item.items()})
                self.assertEqual(record, original)
        nodes = tables.rows(self.records['network_nodes'], 'network_nodes')
        self.assertEqual([item['active'] for item in nodes], [True, False, True, True])
        for view in ('custom_metrics', 'paired_metrics'):
            self.assertTrue(all(row['seed'] == str(2**64-1) for row in tables.rows(self.records[view], view)))
        from tools.experiment.digest import wrap
        altered = copy.deepcopy(self.records['custom_metrics']['payload'])
        for candidate in altered['results']:
            for replica in candidate['replicas']:
                for sample in replica['samples']:
                    sample['metrics'] = dict(reversed(list(sample['metrics'].items())))
        self.assertEqual(tables.rows(wrap(altered), 'custom_metrics'), tables.rows(self.records['custom_metrics'], 'custom_metrics'))
        paired_rows = tables.rows(self.records['paired_metrics'], 'paired_metrics')
        self.assertEqual([r['difference'] for r in paired_rows if r['metric'] == 'value'], [0.0, 1.0])
        self.assertTrue(all(r['difference'] is None for r in paired_rows if r['metric'] == 'nullable'))

    def test_empty_tables_and_validation(self):
        empty = ns.create(False, 0, [], [])
        self.assertEqual(tables.rows(empty, 'network_edges'), [])
        self.assertEqual(tables.to_csv(empty, 'network_edges'), 'source,target,directed\n')
        with self.assertRaises(ValueError): tables.rows(empty, 'missing')
        with self.assertRaises(ValueError): tables.rows(empty, 'custom_metrics')
        tampered = copy.deepcopy(self.records['paired_metrics'])
        tampered['payload']['model'] = 'forged'
        with self.assertRaises(ValueError): tables.to_csv(tampered, 'paired_metrics')
        large = ns.create(True, 250001, [], [])
        with self.assertRaisesRegex(ValueError, '250000'): tables.rows(large, 'network_nodes')
        axis = {'name':'x','lower':2**53+1,'upper':2**53+4}
        malformed = {'format_version':1, 'sampler':'python-random-latin-hypercube-v1', 'dimensions':[axis], 'points':[{'x':2**53+2}]}
        with self.assertRaisesRegex(ValueError, 'float64'): tables.rows(malformed, 'design_points')

    @unittest.skipUnless(importlib.util.find_spec('pandas'), 'optional pandas is not installed')
    def test_five_pandas_views(self):
        import pandas as pd
        for view, record in self.records.items():
            with self.subTest(view=view):
                frame = tables.to_pandas(record, view)
                expected = tables.rows(record, view)
                self.assertEqual(list(frame.columns), [name for name, _ in tables.SCHEMAS[view]])
                self.assertEqual(len(frame), len(expected))
                for row, item in zip(frame.to_dict('records'), expected):
                    for name, value in item.items():
                        if value is None: self.assertTrue(pd.isna(row[name]))
                        else: self.assertEqual(row[name], value)
        empty = tables.to_pandas(ns.create(False,0,[],[]), 'network_edges')
        self.assertEqual([str(x) for x in empty.dtypes], ['Int64','Int64','boolean'])
        self.assertEqual(str(tables.to_pandas(self.records['paired_metrics'], 'paired_metrics')['seed'].dtype), 'string')

    @unittest.skipUnless(importlib.util.find_spec('polars'), 'optional polars is not installed')
    def test_five_polars_views(self):
        import polars as pl
        for view, record in self.records.items():
            with self.subTest(view=view): self.assertEqual(tables.to_polars(record, view).to_dicts(), tables.rows(record, view))
        empty = tables.to_polars(ns.create(False,0,[],[]), 'network_edges')
        self.assertEqual(empty.schema, {'source':pl.Int64,'target':pl.Int64,'directed':pl.Boolean})
        self.assertEqual(tables.to_polars(self.records['paired_metrics'], 'paired_metrics').schema['seed'], pl.String)

    @unittest.skipUnless(importlib.util.find_spec('pyarrow'), 'optional pyarrow is not installed')
    def test_five_arrow_views(self):
        import pyarrow as pa
        for view, record in self.records.items():
            with self.subTest(view=view): self.assertEqual(tables.to_arrow(record, view).to_pylist(), tables.rows(record, view))
        empty = tables.to_arrow(ns.create(False,0,[],[]), 'network_edges')
        self.assertEqual(empty.schema, pa.schema([('source',pa.int64()),('target',pa.int64()),('directed',pa.bool_())]))
        self.assertEqual(tables.to_arrow(self.records['paired_metrics'], 'paired_metrics').schema.field('seed').type, pa.string())
