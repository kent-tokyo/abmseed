"""Typed table exports for five existing research record views.

Optional pandas, Polars and PyArrow imports happen only when requested. Seed
and tick identifiers remain decimal strings across every output format.
"""
import csv
import io
import math
from . import custom_model_batch, network_snapshot, paired_metric_series
from .validate_design import validate_design

MAX_ROWS = 250_000
SCHEMAS = {
    'network_nodes': (('node_id', 'int'), ('active', 'bool'), ('directed', 'bool')),
    'network_edges': (('source', 'int'), ('target', 'int'), ('directed', 'bool')),
    'design_points': (('sample_index', 'int'), ('parameter', 'str'), ('value', 'float'), ('lower', 'float'), ('upper', 'float')),
    'custom_metrics': (('model', 'str'), ('revision', 'str'), ('candidate', 'str'), ('seed', 'str'), ('tick', 'str'), ('metric', 'str'), ('value', 'float')),
    'paired_metrics': (('model', 'str'), ('baseline_label', 'str'), ('treatment_label', 'str'), ('seed', 'str'), ('tick', 'str'), ('metric', 'str'), ('baseline', 'float'), ('treatment', 'float'), ('difference', 'float')),
}


def _check_view(view):
    if type(view) is not str or view not in SCHEMAS:
        raise ValueError('unknown table view')
    return SCHEMAS[view]


def _limit(count):
    if count > MAX_ROWS:
        raise ValueError('table exceeds 250000 rows')


def _exact_float(value):
    try:
        result = float(value)
    except (ValueError, OverflowError):
        raise ValueError('design value cannot be represented as float64') from None
    if not math.isfinite(result) or (type(value) is int and int(result) != value):
        raise ValueError('design value cannot be represented as float64')
    return result


def rows(record, view):
    """Return a typed, detached list of row dictionaries after record validation."""
    _check_view(view)
    result = []
    if view in ('network_nodes', 'network_edges'):
        data = network_snapshot.inspect(record)
        if view == 'network_nodes':
            _limit(data['slots'])
            removed = set(data['removed'])
            return [{'node_id': i, 'active': i not in removed, 'directed': data['directed']} for i in range(data['slots'])]
        _limit(len(data['edges']))
        return [{'source': a, 'target': b, 'directed': data['directed']} for a, b in data['edges']]
    if view == 'design_points':
        if not isinstance(record, dict) or not isinstance(record.get('dimensions'), list) or not isinstance(record.get('points'), list):
            raise ValueError('invalid design')
        _limit(len(record['dimensions']) * len(record['points']))
        bounds = validate_design(record)
        for index, point in enumerate(record['points']):
            for name, (low, high) in bounds.items():
                result.append({'sample_index': index, 'parameter': name, 'value': _exact_float(point[name]), 'lower': _exact_float(low), 'upper': _exact_float(high)})
        return result
    if view == 'custom_metrics':
        data = custom_model_batch.inspect(record)
        for candidate in data['results']:
            for replica in candidate['replicas']:
                for sample in replica['samples']:
                    for metric in sorted(sample['metrics']):
                        value = sample['metrics'][metric]
                        if len(result) >= MAX_ROWS: raise ValueError('table exceeds 250000 rows')
                        result.append({'model':data['specification']['model'], 'revision':data['specification']['revision'],
                                       'candidate':candidate['id'], 'seed':replica['seed'], 'tick':sample['tick'],
                                       'metric':metric, 'value':value})
        return result
    data = paired_metric_series.inspect(record)
    for replica in data['records']:
        for sample in replica['samples']:
            for metric in data['metrics']:
                if len(result) >= MAX_ROWS: raise ValueError('table exceeds 250000 rows')
                a, b = sample['baseline'][metric], sample['treatment'][metric]
                result.append({'model':data['model'], 'baseline_label':data['baseline_label'], 'treatment_label':data['treatment_label'],
                               'seed':replica['seed'], 'tick':sample['tick'], 'metric':metric, 'baseline':a,
                               'treatment':b, 'difference':b-a if a is not None and b is not None else None})
    return result


def to_csv(record, view):
    """Return RFC-style CSV text; null numeric cells are empty."""
    schema = _check_view(view)
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=[name for name, _ in schema], lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows(record, view))
    return buffer.getvalue()


def to_pandas(record, view):
    """Create a pandas DataFrame with explicit nullable dtypes, including empty tables."""
    try:
        import pandas as pd
    except ImportError as exc:
        raise ImportError('Install pandas to export a DataFrame') from exc
    schema = _check_view(view)
    data = rows(record, view)
    dtype = {'str':'string', 'int':'Int64', 'bool':'boolean', 'float':'Float64'}
    return pd.DataFrame({name: pd.array([row[name] for row in data], dtype=dtype[kind]) for name, kind in schema})


def to_polars(record, view):
    """Create a Polars DataFrame with an explicit stable schema."""
    try:
        import polars as pl
    except ImportError as exc:
        raise ImportError('Install polars to export a DataFrame') from exc
    schema = _check_view(view)
    data = rows(record, view)
    dtype = {'str':pl.String, 'int':pl.Int64, 'bool':pl.Boolean, 'float':pl.Float64}
    return pl.DataFrame({name: [row[name] for row in data] for name, _ in schema},
                        schema={name:dtype[kind] for name, kind in schema}, strict=True)


def to_arrow(record, view):
    """Create a PyArrow Table with an explicit stable schema."""
    try:
        import pyarrow as pa
    except ImportError as exc:
        raise ImportError('Install pyarrow to export an Arrow table') from exc
    schema = _check_view(view)
    dtype = {'str':pa.string(), 'int':pa.int64(), 'bool':pa.bool_(), 'float':pa.float64()}
    return pa.Table.from_pylist(rows(record, view), schema=pa.schema([(name,dtype[kind]) for name,kind in schema]))
