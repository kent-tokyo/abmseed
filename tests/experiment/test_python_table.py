import csv
import io
import json
import math
import unittest

from abmseed.table import Table

SCHEMA = {'group': 'str', 'value': 'float', 'seed': 'str', 'enabled': 'bool'}
ROWS = [
    {'group': 'a', 'value': 1.0, 'seed': str(2**64 - 1), 'enabled': True},
    {'group': 'b', 'value': None, 'seed': '2', 'enabled': False},
    {'group': 'a', 'value': 3.0, 'seed': '3', 'enabled': True},
]


class PythonTableTests(unittest.TestCase):
    def setUp(self): self.table = Table.from_records(ROWS, schema=SCHEMA)

    def test_01_from_records(self): self.assertEqual(self.table.records(), ROWS)
    def test_02_from_columns(self):
        table = Table.from_columns({'group': ['a', 'b'], 'value': [1.0, None]}, schema={'group': 'str', 'value': 'float'})
        self.assertEqual(table.row_count(), 2)
        self.assertEqual(table.records()[1]['value'], None)
    def test_03_columns(self): self.assertEqual(self.table.columns(), list(SCHEMA))
    def test_04_schema(self): self.assertEqual(self.table.schema(), SCHEMA)
    def test_05_row_count(self): self.assertEqual(self.table.row_count(), 3)
    def test_06_records_are_detached(self):
        records = self.table.records(); records[0]['group'] = 'changed'
        self.assertEqual(self.table.records()[0]['group'], 'a')
        schema = self.table.schema(); schema['group'] = 'int'
        self.assertEqual(self.table.schema()['group'], 'str')
    def test_07_column(self): self.assertEqual(self.table.column('value'), [1.0, None, 3.0])
    def test_08_select(self):
        selected = self.table.select(['seed', 'group'])
        self.assertEqual(selected.columns(), ['seed', 'group'])
        self.assertEqual(selected.records()[0]['seed'], str(2**64 - 1))
    def test_09_drop(self): self.assertEqual(self.table.drop(['enabled', 'seed']).columns(), ['group', 'value'])
    def test_10_rename(self): self.assertEqual(self.table.rename({'group': 'condition'}).columns(), ['condition', 'value', 'seed', 'enabled'])
    def test_11_with_column(self):
        result = self.table.with_column('tick', [1, 2, 3])
        self.assertEqual(result.column('tick'), [1, 2, 3])
        self.assertEqual(result.schema()['tick'], 'int')
        self.assertNotIn('tick', self.table.columns())
    def test_12_filter_equal(self):
        self.assertEqual(self.table.filter_equal('group', 'a').row_count(), 2)
        self.assertEqual(self.table.filter_equal('value', None).row_count(), 1)
    def test_13_filter_range(self):
        self.assertEqual(self.table.filter_range('value', 1.0, 2.0).column('value'), [1.0])
        with self.assertRaises(ValueError): self.table.filter_range('value', 1, 2)
    def test_14_sort(self):
        self.assertEqual(self.table.sort(['value']).column('value'), [1.0, 3.0, None])
        self.assertEqual(self.table.sort(['value'], descending=True).column('value'), [3.0, 1.0, None])
    def test_15_slice(self): self.assertEqual(self.table.slice(1, 3).column('group'), ['b', 'a'])
    def test_16_head(self): self.assertEqual(self.table.head(2).row_count(), 2)
    def test_17_tail(self): self.assertEqual(self.table.tail(1).column('seed'), ['3'])
    def test_18_distinct(self):
        table = Table.from_records([{'x': 1}, {'x': 1}, {'x': 2}])
        self.assertEqual(table.distinct().records(), [{'x': 1}, {'x': 2}])
    def test_19_concat(self): self.assertEqual(self.table.head(1).concat(self.table.tail(1)).row_count(), 2)
    def test_20_group_count(self): self.assertEqual(self.table.group_count(['group']).records(), [{'group': 'a', 'count': 2}, {'group': 'b', 'count': 1}])
    def test_21_group_mean(self):
        result = self.table.group_mean(['group'], 'value')
        self.assertEqual(result.records(), [{'group': 'a', 'mean': 2.0}, {'group': 'b', 'mean': None}])
        self.assertEqual(result.schema()['mean'], 'float')
    def test_22_group_min(self): self.assertEqual(self.table.group_min(['group'], 'value').records(), [{'group': 'a', 'min': 1.0}, {'group': 'b', 'min': None}])
    def test_23_group_max(self): self.assertEqual(self.table.group_max(['group'], 'value').records(), [{'group': 'a', 'max': 3.0}, {'group': 'b', 'max': None}])
    def test_24_left_join(self):
        left = Table.from_records([{'id': 1}, {'id': 2}, {'id': None}], schema={'id': 'int'})
        right = Table.from_records([{'id': 1, 'label': 'one'}, {'id': None, 'label': 'missing'}], schema={'id': 'int', 'label': 'str'})
        self.assertEqual(left.left_join(right, ['id']).records(), [{'id': 1, 'label': 'one'}, {'id': 2, 'label': None}, {'id': None, 'label': None}])
        duplicate = Table.from_records([{'id': 1, 'label': 'a'}, {'id': 1, 'label': 'b'}])
        with self.assertRaises(ValueError): left.left_join(duplicate, ['id'])
    def test_25_to_json(self): self.assertEqual(json.loads(self.table.to_json())['records'], ROWS)
    def test_26_from_json(self):
        result = Table.from_json(self.table.to_json())
        self.assertEqual(result.schema(), SCHEMA)
        self.assertEqual(result.records(), ROWS)
    def test_27_to_csv(self):
        table = Table.from_records([{'name': '=cmd', 'text': '  +cmd', 'number': -1}])
        safe = list(csv.DictReader(io.StringIO(table.to_csv())))[0]
        raw = list(csv.DictReader(io.StringIO(table.to_csv(spreadsheet_safe=False))))[0]
        self.assertEqual(safe, {'name': "'=cmd", 'text': "'  +cmd", 'number': '-1'})
        self.assertEqual(raw['name'], '=cmd')

    def test_28_pandas_roundtrip(self):
        try: import pandas as pd
        except ImportError: self.skipTest('pandas is not installed')
        frame = self.table.to_pandas()
        self.assertTrue(all(dtype == object for dtype in frame.dtypes))
        result = Table.from_pandas(frame, schema=SCHEMA)
        self.assertEqual(result.records(), ROWS)
        empty = Table.from_records([], schema=SCHEMA)
        self.assertEqual(Table.from_pandas(empty.to_pandas(), schema=SCHEMA).schema(), SCHEMA)
        missing = pd.DataFrame({'x': pd.Series([1.0, float('nan'), pd.NA], dtype=object)})
        self.assertEqual(Table.from_pandas(missing, schema={'x': 'float'}).column('x'), [1.0, None, None])
        with self.assertRaises(ValueError): Table.from_pandas(pd.DataFrame({'x': range(10001)}))

    def test_29_polars_roundtrip(self):
        try: import polars as pl
        except ImportError: self.skipTest('polars is not installed')
        frame = self.table.to_polars()
        self.assertEqual(frame.schema['value'], pl.Float64)
        self.assertEqual(Table.from_polars(frame).records(), ROWS)
        empty = Table.from_records([], schema=SCHEMA)
        self.assertEqual(Table.from_polars(empty.to_polars()).schema(), SCHEMA)
        all_null = Table.from_records([{'x': None}], schema={'x': 'int'})
        self.assertEqual(Table.from_polars(all_null.to_polars()).schema(), {'x': 'int'})
        with self.assertRaises(ValueError): Table.from_polars(pl.DataFrame({'x': [1]}, schema={'x': pl.UInt64}))
        with self.assertRaises(ValueError): Table.from_polars(pl.DataFrame({'x': list(range(10001))}, schema={'x': pl.Int64}))

    def test_30_arrow_roundtrip(self):
        try: import pyarrow as pa
        except ImportError: self.skipTest('pyarrow is not installed')
        arrow = self.table.to_arrow()
        self.assertEqual(arrow.schema.field('value').type, pa.float64())
        self.assertEqual(Table.from_arrow(arrow).records(), ROWS)
        empty = Table.from_records([], schema=SCHEMA)
        self.assertEqual(Table.from_arrow(empty.to_arrow()).schema(), SCHEMA)
        all_null = Table.from_records([{'x': None}], schema={'x': 'int'})
        self.assertEqual(Table.from_arrow(all_null.to_arrow()).schema(), {'x': 'int'})
        with self.assertRaises(ValueError): Table.from_arrow(pa.table({'x': pa.array([1], type=pa.uint64())}))
        with self.assertRaises(ValueError): Table.from_arrow(pa.table({'x': pa.array(range(10001), type=pa.int64())}))

    def test_empty_and_null_schema(self):
        empty = Table.from_records([], schema={'x': 'int', 'y': 'str'})
        self.assertEqual(empty.select(['y']).schema(), {'y': 'str'})
        self.assertEqual(empty.to_json(), Table.from_json(empty.to_json()).to_json())
        with self.assertRaises(ValueError): Table.from_records([])
        self.assertEqual(Table.from_columns({'x': []}, schema={'x': 'int'}).schema(), {'x': 'int'})
        self.assertEqual(empty.with_column('z', [], dtype='float').schema()['z'], 'float')

    def test_group_mean_underflow_and_offset(self):
        tiny = Table.from_records([{'k': 'x', 'x': 5e-324}, {'k': 'x', 'x': 0.0}, {'k': 'x', 'x': 0.0}])
        self.assertIsNone(tiny.group_mean(['k'], 'x').records()[0]['mean'])
        offset = Table.from_records([{'k': 'x', 'x': 10**16}, {'k': 'x', 'x': 10**16 + 2}])
        self.assertEqual(offset.group_mean(['k'], 'x').records()[0]['mean'], 10**16)

    def test_null_join_and_grouping(self):
        table = Table.from_records([{'k': None, 'x': 1}, {'k': None, 'x': 2}], schema={'k': 'str', 'x': 'int'})
        self.assertEqual(table.group_count(['k']).records(), [{'k': None, 'count': 2}])
        right = Table.from_records([{'k': None, 'y': 7}], schema={'k': 'str', 'y': 'int'})
        self.assertEqual(table.left_join(right, ['k']).column('y'), [None, None])

    def test_invalid_json_and_numerics(self):
        calls = [lambda: Table.from_json('{"version":1,"version":1,"schema":{},"records":[]}'),
                 lambda: Table.from_json('{"version":1,"schema":{"x":"float"},"records":[{"x":NaN}]}'),
                 lambda: Table.from_records([{'x': float('inf')}]), lambda: Table.from_records([{'x': 2**63}]),
                 lambda: Table.from_records([{'x': 1}, {'x': 1.0}]), lambda: Table.from_records([{'x': 1}, {'y': 2}]),
                 lambda: Table.from_records([{'=cmd': 1}]), lambda: Table.from_records([{'x': [1]}]),
                 lambda: Table.from_records([{'x': 1}], schema={'x': 'null'}), lambda: Table.from_records([{'x': 1}] * 10001),
                 lambda: Table.from_records([{'x': 'x' * 4096}] * 300), lambda: self.table.select([]),
                 lambda: self.table.drop(self.table.columns()), lambda: self.table.rename({'group': 'seed'}),
                 lambda: self.table.slice(3, 2), lambda: self.table.sort(['missing']),
                 lambda: self.table.filter_equal('group', 1), lambda: self.table.to_csv(spreadsheet_safe=1)]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()


if __name__ == '__main__': unittest.main()
