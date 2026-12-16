"""Small typed experiment tables with optional dataframe interoperability.

Tables are immutable copies. Columns have one scalar type plus optional nulls;
large u64 identifiers should be carried as decimal strings.
"""
from __future__ import annotations

import csv
from decimal import Decimal, localcontext
import io
import json
import math
import re
from typing import Any

Cell = bool | int | float | str | None
_MAX_ROWS = 10_000
_MAX_COLUMNS = 64
_MAX_CELLS = 200_000
_MAX_TEXT = 1_000_000
_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
_TYPES = {'null', 'bool', 'int', 'float', 'str'}


def _name(value: Any) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise ValueError('invalid column name')
    return value


def _cell(value: Any) -> tuple[Cell, str]:
    if value is None:
        return None, 'null'
    if type(value) is bool:
        return value, 'bool'
    if type(value) is int and -(2**63) <= value < 2**63:
        return value, 'int'
    if type(value) is float and math.isfinite(value) and abs(value) <= 1e100:
        return value, 'float'
    if type(value) is str and len(value) <= 4096:
        return value, 'str'
    raise ValueError('unsupported cell value')


def _schema(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or not 1 <= len(value) <= _MAX_COLUMNS:
        raise ValueError('schema must have 1 to 64 columns')
    result = {}
    for key, dtype in value.items():
        _name(key)
        if not isinstance(dtype, str) or dtype not in _TYPES:
            raise ValueError('unsupported column type')
        result[key] = dtype
    return result


def _keys(value: Any, schema: dict[str, str]) -> list[str]:
    if not isinstance(value, list) or not value or any(not isinstance(k, str) or k not in schema for k in value) or len(set(value)) != len(value):
        raise ValueError('expected distinct existing column names')
    return value[:]


def _json_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError('non-finite JSON number')


class Table:
    """An immutable, bounded table of typed, nullable scalar columns."""

    def __init__(self, records: list[dict[str, Cell]], *, schema: dict[str, str] | None = None):
        if not isinstance(records, list) or len(records) > _MAX_ROWS:
            raise ValueError('records must be a list of at most 10000 rows')
        declared = None if schema is None else _schema(schema)
        if records:
            if not isinstance(records[0], dict):
                raise ValueError('each record must be an object')
            names = list(records[0]) if declared is None else list(declared)
        elif declared is not None:
            names = list(declared)
        else:
            raise ValueError('empty records require an explicit schema')
        if not 1 <= len(names) <= _MAX_COLUMNS or any(_name(k) != k for k in names):
            raise ValueError('invalid columns')
        if len(records) * len(names) > _MAX_CELLS:
            raise ValueError('table exceeds cell budget')
        inferred = {name: 'null' for name in names}
        rows = []
        text_size = 0
        for record in records:
            if not isinstance(record, dict) or set(record) != set(names):
                raise ValueError('all records must have the same columns')
            row = []
            for name in names:
                value, dtype = _cell(record[name])
                text_size += len(value) if isinstance(value, str) else 0
                if text_size > _MAX_TEXT:
                    raise ValueError('table exceeds text budget')
                expected = declared[name] if declared is not None else inferred[name]
                if dtype != 'null':
                    if expected not in ('null', dtype):
                        raise ValueError('column contains mixed types')
                    if declared is not None and expected == 'null':
                        raise ValueError('null column cannot contain values')
                    inferred[name] = dtype
                row.append(value)
            rows.append(tuple(row))
        self._schema = declared if declared is not None else inferred
        self._columns = tuple(names)
        self._rows = tuple(rows)

    @classmethod
    def from_records(cls, records: list[dict[str, Cell]], *, schema: dict[str, str] | None = None) -> Table:
        return cls(records, schema=schema)

    @classmethod
    def from_columns(cls, columns: dict[str, list[Cell]], *, schema: dict[str, str] | None = None) -> Table:
        if not isinstance(columns, dict) or not 1 <= len(columns) <= _MAX_COLUMNS:
            raise ValueError('invalid columns')
        names = [_name(k) for k in columns]
        if any(not isinstance(v, list) for v in columns.values()) or len({len(v) for v in columns.values()}) != 1:
            raise ValueError('columns must be equally sized lists')
        n = len(next(iter(columns.values())))
        if n > _MAX_ROWS or n * len(names) > _MAX_CELLS:
            raise ValueError('table exceeds resource limits')
        if schema is not None and set(_schema(schema)) != set(names):
            raise ValueError('schema does not match columns')
        declared = None if schema is None else {name: schema[name] for name in names}
        if n == 0 and declared is None:
            raise ValueError('empty columns require an explicit schema')
        return cls([dict(zip(names, row)) for row in zip(*columns.values())], schema=declared)

    def columns(self) -> list[str]:
        return list(self._columns)

    def schema(self) -> dict[str, str]:
        return self._schema.copy()

    def row_count(self) -> int:
        return len(self._rows)

    def records(self) -> list[dict[str, Cell]]:
        return [dict(zip(self._columns, row)) for row in self._rows]

    def column(self, name: str) -> list[Cell]:
        _keys([name], self._schema)
        index = self._columns.index(name)
        return [row[index] for row in self._rows]

    def select(self, columns: list[str]) -> Table:
        names = _keys(columns, self._schema)
        return Table([{name: row[name] for name in names} for row in self.records()], schema={name: self._schema[name] for name in names})

    def drop(self, columns: list[str]) -> Table:
        removed = set(_keys(columns, self._schema))
        keep = [name for name in self._columns if name not in removed]
        if not keep:
            raise ValueError('cannot drop every column')
        return self.select(keep)

    def rename(self, mapping: dict[str, str]) -> Table:
        if not isinstance(mapping, dict) or any(key not in self._schema for key in mapping):
            raise ValueError('invalid rename mapping')
        names = [_name(mapping.get(name, name)) for name in self._columns]
        if len(set(names)) != len(names):
            raise ValueError('duplicate renamed column')
        schema = dict(zip(names, (self._schema[name] for name in self._columns)))
        return Table([dict(zip(names, row)) for row in self._rows], schema=schema)

    def with_column(self, name: str, values: list[Cell], *, dtype: str | None = None) -> Table:
        _name(name)
        if name in self._schema or not isinstance(values, list) or len(values) != len(self._rows):
            raise ValueError('invalid new column')
        probe = Table.from_columns({name: values}, schema={name: dtype} if dtype is not None else ({name: 'null'} if not values else None))
        records = self.records()
        for row, value in zip(records, values):
            row[name] = value
        return Table(records, schema={**self._schema, name: probe._schema[name]})

    def filter_equal(self, name: str, value: Cell) -> Table:
        _keys([name], self._schema)
        clean, dtype = _cell(value)
        if dtype not in ('null', self._schema[name]):
            raise ValueError('filter type does not match column')
        return Table([row for row in self.records() if row[name] == clean], schema=self.schema())

    def filter_range(self, name: str, lower: Cell, upper: Cell) -> Table:
        _keys([name], self._schema)
        dtype = self._schema[name]
        lo, lt = _cell(lower); hi, ht = _cell(upper)
        if dtype not in ('int', 'float') or lt != dtype or ht != dtype or lo > hi:
            raise ValueError('bounds must match a numeric column and be ordered')
        return Table([row for row in self.records() if row[name] is not None and lo <= row[name] <= hi], schema=self.schema())

    def sort(self, columns: list[str], *, descending: bool = False) -> Table:
        names = _keys(columns, self._schema)
        if type(descending) is not bool:
            raise ValueError('descending must be boolean')
        rows = self.records()
        for name in reversed(names):
            nonnull = [row for row in rows if row[name] is not None]
            null = [row for row in rows if row[name] is None]
            rows = sorted(nonnull, key=lambda row: row[name], reverse=descending) + null
        return Table(rows, schema=self.schema())

    def slice(self, start: int, stop: int) -> Table:
        if type(start) is not int or type(stop) is not int or not 0 <= start <= stop <= len(self._rows):
            raise ValueError('invalid slice')
        return Table(self.records()[start:stop], schema=self.schema())

    def head(self, count: int) -> Table:
        if type(count) is not int or count < 0:
            raise ValueError('invalid count')
        return self.slice(0, min(count, len(self._rows)))

    def tail(self, count: int) -> Table:
        if type(count) is not int or count < 0:
            raise ValueError('invalid count')
        return self.slice(max(0, len(self._rows) - count), len(self._rows))

    def distinct(self) -> Table:
        seen = set()
        rows = []
        for row in self._rows:
            if row not in seen:
                seen.add(row); rows.append(dict(zip(self._columns, row)))
        return Table(rows, schema=self.schema())

    def concat(self, other: Table) -> Table:
        if not isinstance(other, Table) or self._schema != other._schema or self._columns != other._columns:
            raise ValueError('tables must have identical ordered schemas')
        return Table(self.records() + other.records(), schema=self.schema())

    def _groups(self, keys: list[str]) -> tuple[list[str], dict[tuple[Cell, ...], list[dict[str, Cell]]]]:
        names = _keys(keys, self._schema)
        groups: dict[tuple[Cell, ...], list[dict[str, Cell]]] = {}
        for row in self.records():
            groups.setdefault(tuple(row[name] for name in names), []).append(row)
        return names, groups

    def group_count(self, keys: list[str]) -> Table:
        names, groups = self._groups(keys)
        if 'count' in names:
            raise ValueError('group key conflicts with result column')
        rows = [dict(zip(names, key), count=len(values)) for key, values in groups.items()]
        return Table(rows, schema={**{name: self._schema[name] for name in names}, 'count': 'int'})

    def _group_metric(self, keys: list[str], metric: str, operation: str) -> Table:
        names, groups = self._groups(keys)
        _keys([metric], self._schema)
        if operation in names or metric in names:
            raise ValueError('group and result columns must be distinct')
        dtype = self._schema[metric]
        if operation == 'mean' and dtype not in ('int', 'float'):
            raise ValueError('mean requires a numeric column')
        if operation in ('min', 'max') and dtype == 'null':
            raise ValueError('min/max require a typed column')
        rows = []
        for key, group in groups.items():
            values = [row[metric] for row in group if row[metric] is not None]
            if not values:
                value = None
            elif operation == 'mean':
                with localcontext() as context:
                    context.prec = 450
                    exact = sum((Decimal(str(v)) for v in values), Decimal(0)) / len(values)
                    rounded = float(exact)
                    value = None if rounded == 0 and exact != 0 else rounded
            else:
                value = min(values) if operation == 'min' else max(values)
            rows.append(dict(zip(names, key), **{operation: value}))
        result_type = 'float' if operation == 'mean' else dtype
        return Table(rows, schema={**{name: self._schema[name] for name in names}, operation: result_type})

    def group_mean(self, keys: list[str], metric: str) -> Table:
        return self._group_metric(keys, metric, 'mean')

    def group_min(self, keys: list[str], metric: str) -> Table:
        return self._group_metric(keys, metric, 'min')

    def group_max(self, keys: list[str], metric: str) -> Table:
        return self._group_metric(keys, metric, 'max')

    def left_join(self, right: Table, on: list[str]) -> Table:
        if not isinstance(right, Table):
            raise ValueError('right must be a Table')
        names = _keys(on, self._schema)
        _keys(names, right._schema)
        if any(self._schema[name] != right._schema[name] for name in names):
            raise ValueError('join key types must match')
        extras = [name for name in right._columns if name not in names]
        if any(name in self._schema for name in extras):
            raise ValueError('rename overlapping non-key columns before joining')
        index = {}
        for row in right.records():
            key = tuple(row[name] for name in names)
            if any(value is None for value in key):
                continue
            if key in index:
                raise ValueError('right join keys must be unique')
            index[key] = row
        result = []
        for row in self.records():
            key = tuple(row[name] for name in names)
            match = None if any(value is None for value in key) else index.get(key)
            result.append({**row, **{name: match[name] if match is not None else None for name in extras}})
        return Table(result, schema={**self._schema, **{name: right._schema[name] for name in extras}})

    def to_json(self) -> str:
        return json.dumps({'version': 1, 'schema': self.schema(), 'records': self.records()}, ensure_ascii=False, allow_nan=False, separators=(',', ':'))

    @classmethod
    def from_json(cls, text: str) -> Table:
        if not isinstance(text, str) or len(text) > 8_000_000:
            raise ValueError('invalid JSON input')
        data = json.loads(text, object_pairs_hook=_json_pairs, parse_constant=_reject_constant)
        if not isinstance(data, dict) or set(data) != {'version', 'schema', 'records'} or type(data['version']) is not int or data['version'] != 1:
            raise ValueError('invalid table JSON')
        return cls(data['records'], schema=data['schema'])

    def to_csv(self, *, spreadsheet_safe: bool = True) -> str:
        if type(spreadsheet_safe) is not bool:
            raise ValueError('spreadsheet_safe must be boolean')
        stream = io.StringIO(newline='')
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(self._columns)
        for row in self._rows:
            values = []
            for value in row:
                if spreadsheet_safe and isinstance(value, str) and (value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(('=', '+', '-', '@'))):
                    value = "'" + value
                values.append(value)
            writer.writerow(values)
        return stream.getvalue()

    def to_pandas(self) -> Any:
        import pandas as pd
        return pd.DataFrame({name: pd.Series(self.column(name), dtype=object) for name in self._columns}, columns=self.columns(), dtype=object)

    @classmethod
    def from_pandas(cls, frame: Any, *, schema: dict[str, str] | None = None) -> Table:
        import pandas as pd
        if not isinstance(frame, pd.DataFrame) or not frame.columns.is_unique:
            raise ValueError('expected a pandas DataFrame with unique columns')
        if len(frame) > _MAX_ROWS or len(frame.columns) > _MAX_COLUMNS or len(frame) * len(frame.columns) > _MAX_CELLS:
            raise ValueError('dataframe exceeds resource limits')
        names = [_name(name) for name in frame.columns.tolist()]
        def convert(value: Any) -> Cell:
            if value is pd.NA or value is pd.NaT:
                return None
            if type(value).__module__.startswith('numpy') and hasattr(value, 'item'):
                value = value.item()
            if type(value) is float and math.isnan(value):
                return None
            return _cell(value)[0]
        columns = {name: [convert(v) for v in frame[name].tolist()] for name in names}
        return cls.from_columns(columns, schema=schema)

    def to_polars(self) -> Any:
        import polars as pl
        types = {'null': pl.Null, 'bool': pl.Boolean, 'int': pl.Int64, 'float': pl.Float64, 'str': pl.String}
        return pl.DataFrame({name: self.column(name) for name in self._columns}, schema={name: types[self._schema[name]] for name in self._columns}, strict=True)

    @classmethod
    def from_polars(cls, frame: Any) -> Table:
        import polars as pl
        if not isinstance(frame, pl.DataFrame):
            raise ValueError('expected a polars DataFrame')
        if frame.height > _MAX_ROWS or frame.width > _MAX_COLUMNS or frame.height * frame.width > _MAX_CELLS:
            raise ValueError('dataframe exceeds resource limits')
        types = {pl.Null: 'null', pl.Boolean: 'bool', pl.Int64: 'int', pl.Float64: 'float', pl.String: 'str'}
        if any(dtype not in types for dtype in frame.schema.values()):
            raise ValueError('unsupported polars column type')
        schema = {_name(name): types[dtype] for name, dtype in frame.schema.items()}
        return cls.from_columns(frame.to_dict(as_series=False), schema=schema)

    def to_arrow(self) -> Any:
        import pyarrow as pa
        types = {'null': pa.null(), 'bool': pa.bool_(), 'int': pa.int64(), 'float': pa.float64(), 'str': pa.string()}
        schema = pa.schema([(name, types[self._schema[name]]) for name in self._columns])
        return pa.Table.from_pydict({name: self.column(name) for name in self._columns}, schema=schema)

    @classmethod
    def from_arrow(cls, table: Any) -> Table:
        import pyarrow as pa
        if not isinstance(table, pa.Table):
            raise ValueError('expected a pyarrow Table')
        if table.num_rows > _MAX_ROWS or table.num_columns > _MAX_COLUMNS or table.num_rows * table.num_columns > _MAX_CELLS:
            raise ValueError('arrow table exceeds resource limits')
        types = {pa.null(): 'null', pa.bool_(): 'bool', pa.int64(): 'int', pa.float64(): 'float', pa.string(): 'str'}
        if len(set(table.column_names)) != len(table.column_names) or any(field.type not in types for field in table.schema):
            raise ValueError('unsupported arrow schema')
        schema = {_name(field.name): types[field.type] for field in table.schema}
        return cls.from_columns(table.to_pydict(), schema=schema)
