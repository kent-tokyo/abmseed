"""Portable, provenance-aware empirical observation datasets.

The digest is an integrity check, not proof of provenance or data authenticity.
"""
from collections import defaultdict
import copy
import csv
import json
import math
import platform
import random
import statistics
import sys

from .record_version import is_version_one
from . import paired_metric_series as paired
from .digest import canonical, load_json, verify, wrap

MAX_ROWS = 100_000
MAX_FOLD_WORK = 1_000_000
MAX_VALUE = 1e100
_FIELDS = ('id', 'tick', 'metric', 'value', 'weight', 'unit')


def _number(value, name):
    result = paired._numeric(value)
    if result is None or abs(result) > MAX_VALUE:
        raise ValueError(f'{name} must be finite and within the supported range')
    return result


def _text(value, name, maximum, empty=False):
    if type(value) is not str or len(value) > maximum or (not empty and not value):
        raise ValueError(f'invalid {name}')
    return value


def _metadata(metadata):
    if type(metadata) is not dict or set(metadata) != {'name', 'source', 'description'}:
        raise ValueError('invalid dataset metadata')
    return {'name': paired._name(metadata['name']), 'source': _text(metadata['source'], 'source', 2048),
            'description': _text(metadata['description'], 'description', 4096, empty=True)}


def _rows(rows):
    if type(rows) is not list or len(rows) > MAX_ROWS:
        raise ValueError('rows must be an array within the row limit')
    result, seen = [], set()
    for row in rows:
        if type(row) is not dict or set(row) != set(_FIELDS):
            raise ValueError('invalid observation fields')
        ident = paired._name(row['id'])
        if ident in seen:
            raise ValueError('observation IDs must be distinct')
        seen.add(ident)
        weight = _number(row['weight'], 'weight')
        if weight <= 0:
            raise ValueError('weight must be positive')
        result.append({'id': ident, 'tick': paired._u64(row['tick']), 'metric': paired._name(row['metric']),
                       'value': _number(row['value'], 'value'), 'weight': weight,
                       'unit': _text(row['unit'], 'unit', 64, empty=True)})
    return sorted(result, key=lambda r: (int(r['tick']), r['metric'], r['id']))


def _lineage(lineage):
    if type(lineage) is not dict or set(lineage) != {'operation', 'parents', 'parameters'}:
        raise ValueError('invalid lineage')
    operation = paired._name(lineage['operation'])
    parents = lineage['parents']
    if type(parents) is not list or len(parents) > 100:
        raise ValueError('invalid parent list')
    if any(type(p) is not str or len(p) != 64 or any(c not in '0123456789abcdef' for c in p) for p in parents):
        raise ValueError('invalid parent digest')
    if type(lineage['parameters']) is not dict:
        raise ValueError('lineage parameters must be an object')
    canonical(lineage['parameters'])
    return {'operation': operation, 'parents': list(parents), 'parameters': copy.deepcopy(lineage['parameters'])}


def _make(metadata, rows, lineage):
    return wrap({'format_version': 1, 'kind': 'observation-dataset', 'metadata': _metadata(metadata),
                 'lineage': _lineage(lineage), 'rows': _rows(rows)})


def create(metadata, rows):
    return _make(metadata, rows, {'operation':'create', 'parents':[], 'parameters':{}})


def inspect(record):
    value = verify(record)
    if type(value) is not dict or set(value) != {'format_version','kind','metadata','lineage','rows'}:
        raise ValueError('invalid dataset')
    if not is_version_one(value['format_version']) or value['kind'] != 'observation-dataset':
        raise ValueError('unsupported dataset format')
    rebuilt = _make(value['metadata'], value['rows'], value['lineage'])
    if canonical(rebuilt) != canonical(record):
        raise ValueError('noncanonical dataset')
    return copy.deepcopy(value)


def _derive(record, rows, operation, parameters):
    value = inspect(record)
    return _make(value['metadata'], rows, {'operation':operation, 'parents':[record['digest']], 'parameters':parameters})


def read_csv(metadata, source):
    reader = csv.DictReader(source)
    if reader.fieldnames != list(_FIELDS):
        raise ValueError('CSV header must be id,tick,metric,value,weight,unit')
    rows = []
    for row in reader:
        if None in row or any(row.get(key) is None for key in _FIELDS):
            raise ValueError('CSV row must have exactly six fields')
        tick = paired._u64(row['tick'])
        if tick != row['tick']:
            raise ValueError('CSV tick must be canonical')
        try:
            value, weight = float(row['value']), float(row['weight'])
        except ValueError:
            raise ValueError('CSV value and weight must be numbers') from None
        rows.append({'id':row['id'], 'tick':tick, 'metric':row['metric'], 'value':value, 'weight':weight, 'unit':row['unit']})
        if len(rows) > MAX_ROWS:
            raise ValueError('too many rows')
    return _make(metadata, rows, {'operation':'csv-import', 'parents':[], 'parameters':{}})


def write_csv(record, output):
    writer = csv.DictWriter(output, fieldnames=_FIELDS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(inspect(record)['rows'])


def write_jsonl(record, output):
    for row in inspect(record)['rows']:
        output.write(json.dumps(row, ensure_ascii=False, allow_nan=False)+'\n')


def rows(record):
    return inspect(record)['rows']


def metrics(record):
    return sorted({row['metric'] for row in rows(record)})


def units(record):
    return sorted({row['unit'] for row in rows(record)})


def ticks(record):
    return sorted({row['tick'] for row in rows(record)}, key=int)


def _names(values, name):
    if type(values) is not list or any(type(v) is not str for v in values) or len(values) != len(set(values)):
        raise ValueError(f'{name} must be an array of distinct strings')
    return set(values)


def select_metrics(record, names):
    nameset = _names(names, 'names')
    for name in names:
        paired._name(name)
    return _derive(record, [r for r in rows(record) if r['metric'] in nameset], 'select-metrics', {'names':sorted(nameset)})


def select_units(record, names):
    nameset = _names(names, 'names')
    for name in names:
        _text(name, 'unit', 64, empty=True)
    return _derive(record, [r for r in rows(record) if r['unit'] in nameset], 'select-units', {'names':sorted(nameset)})


def select_ids(record, ids):
    wanted = _names(ids, 'ids')
    all_rows = rows(record)
    if not wanted <= {r['id'] for r in all_rows}:
        raise ValueError('unknown observation ID')
    return _derive(record, [r for r in all_rows if r['id'] in wanted], 'select-ids', {'ids':sorted(wanted)})


def exclude_ids(record, ids):
    unwanted = _names(ids, 'ids')
    all_rows = rows(record)
    if not unwanted <= {r['id'] for r in all_rows}:
        raise ValueError('unknown observation ID')
    return _derive(record, [r for r in all_rows if r['id'] not in unwanted], 'exclude-ids', {'ids':sorted(unwanted)})


def select_time(record, start, end):
    start, end = paired._u64(start), paired._u64(end)
    if int(start) > int(end):
        raise ValueError('start must not exceed end')
    return _derive(record, [r for r in rows(record) if int(start) <= int(r['tick']) <= int(end)],
                   'select-time', {'start':start, 'end':end})


def select_value_range(record, minimum, maximum):
    minimum, maximum = _number(minimum, 'minimum'), _number(maximum, 'maximum')
    if minimum > maximum:
        raise ValueError('minimum must not exceed maximum')
    return _derive(record, [r for r in rows(record) if minimum <= r['value'] <= maximum],
                   'select-value-range', {'minimum':minimum, 'maximum':maximum})


def rename_metric(record, old, new):
    old, new = paired._name(old), paired._name(new)
    data = rows(record)
    existing = {r['metric'] for r in data}
    if old not in existing:
        raise ValueError('unknown metric')
    if new != old and new in existing:
        raise ValueError('target metric already exists')
    for row in data:
        if row['metric'] == old:
            row['metric'] = new
    return _derive(record, data, 'rename-metric', {'old':old, 'new':new})


def convert_unit(record, metric, source_unit, target_unit, scale, offset=0):
    metric = paired._name(metric)
    source_unit = _text(source_unit, 'source unit', 64, empty=True)
    target_unit = _text(target_unit, 'target unit', 64, empty=True)
    scale, offset = _number(scale, 'scale'), _number(offset, 'offset')
    if scale == 0:
        raise ValueError('scale must be nonzero')
    data = rows(record)
    selected = [r for r in data if r['metric'] == metric]
    if not selected or any(r['unit'] != source_unit for r in selected):
        raise ValueError('metric must exist and have the specified source unit')
    for row in selected:
        row['value'] = _number(row['value'] * scale + offset, 'converted value')
        row['unit'] = target_unit
    return _derive(record, data, 'convert-unit', {'metric':metric, 'source_unit':source_unit,
                   'target_unit':target_unit, 'scale':scale, 'offset':offset})


def scale_weights(record, factor):
    factor = _number(factor, 'factor')
    if factor <= 0:
        raise ValueError('factor must be positive')
    data = rows(record)
    for row in data:
        row['weight'] = _number(row['weight'] * factor, 'scaled weight')
        if row['weight'] <= 0:
            raise ValueError('scaled weight underflowed')
    return _derive(record, data, 'scale-weights', {'factor':factor})


def normalize_weights(record):
    data = rows(record)
    total = math.fsum(row['weight'] for row in data)
    if not total:
        raise ValueError('cannot normalize an empty dataset')
    for row in data:
        row['weight'] /= total
        if row['weight'] == 0:
            raise ValueError('normalized weight underflowed')
    return _derive(record, data, 'normalize-weights', {})


def shift_ticks(record, offset):
    if type(offset) is not int or not -(2**64-1) <= offset <= 2**64-1:
        raise ValueError('offset outside supported range')
    data = rows(record)
    for row in data:
        row['tick'] = paired._u64(int(row['tick']) + offset)
    return _derive(record, data, 'shift-ticks', {'offset':offset})


def sample(record, count, seed):
    data = rows(record)
    if type(count) is not int or not 0 <= count <= len(data):
        raise ValueError('count exceeds observations')
    seed = paired._u64(seed)
    selected = random.Random(int(seed)).sample(data, count)
    return _derive(record, selected, 'sample', {'count':count, 'seed':seed,
                   'python_implementation':platform.python_implementation(), 'python_version':platform.python_version()})


def split_time(record, cutoff):
    cutoff = paired._u64(cutoff)
    data = rows(record)
    train = [r for r in data if int(r['tick']) <= int(cutoff)]
    test = [r for r in data if int(r['tick']) > int(cutoff)]
    if not train or not test:
        raise ValueError('split requires nonempty training and validation sets')
    return {'training':_derive(record, train, 'time-training', {'cutoff':cutoff}),
            'validation':_derive(record, test, 'time-validation', {'cutoff':cutoff})}


def rolling_folds(record, windows):
    data = rows(record)
    if type(windows) is not list or not windows or len(windows) > 100 or len(windows)*len(data) > MAX_FOLD_WORK:
        raise ValueError('invalid fold count or work limit')
    result, previous = [], 0
    for i, window in enumerate(windows):
        if type(window) is not dict or set(window) != {'start','end'}:
            raise ValueError('invalid window')
        start, end = paired._u64(window['start']), paired._u64(window['end'])
        if not previous <= int(start) < int(end):
            raise ValueError('windows must be ordered, nonoverlapping and nonempty')
        previous = int(end)
        training = [r for r in data if int(r['tick']) < int(start)]
        validation = [r for r in data if int(start) <= int(r['tick']) < int(end)]
        if not training or not validation:
            raise ValueError('each fold requires training and validation observations')
        params = {'fold':i, 'start':start, 'end':end}
        result.append({'training':_derive(record, training, 'fold-training', params),
                       'validation':_derive(record, validation, 'fold-validation', params)})
    return result


def merge(records, metadata):
    if type(records) is not list or not 1 <= len(records) <= 100:
        raise ValueError('records must be a nonempty array of at most 100 datasets')
    result = []
    for record in records:
        result.extend(rows(record))
        if len(result) > MAX_ROWS:
            raise ValueError('merged dataset exceeds row limit')
    return _make(metadata, result, {'operation':'merge', 'parents':[r['digest'] for r in records], 'parameters':{}})


def align_predictions(record, predictions, allow_missing=False):
    data = rows(record)
    if type(allow_missing) is not bool or type(predictions) is not list or len(predictions) > MAX_ROWS:
        raise ValueError('invalid predictions')
    lookup = {}
    for item in predictions:
        if type(item) is not dict or set(item) != {'id','value'}:
            raise ValueError('invalid prediction fields')
        ident = paired._name(item['id'])
        if ident in lookup:
            raise ValueError('duplicate prediction ID')
        lookup[ident] = None if item['value'] is None else _number(item['value'], 'prediction')
    ids = {r['id'] for r in data}
    if not set(lookup) <= ids:
        raise ValueError('unknown prediction ID')
    if not allow_missing and (set(lookup) != ids or any(value is None for value in lookup.values())):
        raise ValueError('predictions must cover every observation')
    return [{'id':r['id'], 'tick':r['tick'], 'metric':r['metric'], 'unit':r['unit'],
             'weight':r['weight'], 'observed':r['value'], 'predicted':lookup.get(r['id'])} for r in data]


def describe(record):
    data = rows(record)
    groups = defaultdict(list)
    for row in data:
        groups[(row['metric'], row['unit'])].append(row['value'])
    return {'observations':len(data), 'first_tick':data[0]['tick'] if data else None,
            'last_tick':data[-1]['tick'] if data else None,
            'groups':[{'metric':metric,'unit':unit,'count':len(values), 'mean':statistics.fmean(values),
                       'minimum':min(values),'maximum':max(values)} for (metric, unit), values in sorted(groups.items())]}


_NAMES = ('inspect','rows','metrics','units','ticks','select_metrics','select_units','select_ids','exclude_ids',
          'select_time','select_value_range','rename_metric','convert_unit','scale_weights','normalize_weights',
          'shift_ticks','sample','split_time','rolling_folds','merge','align_predictions','describe')
_OPERATIONS = {name.replace('_','-'):globals()[name] for name in _NAMES}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*_OPERATIONS, 'create', 'read-csv', 'csv', 'jsonl'):
        raise SystemExit('usage: python -m tools.experiment.observation_dataset OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    command = sys.argv[1]
    if command in ('csv','jsonl'):
        (write_csv if command == 'csv' else write_jsonl)(request['record'], sys.stdout)
    elif command == 'read-csv':
        import io
        result = read_csv(request['metadata'], io.StringIO(request['csv'], newline=''))
        json.dump(result, sys.stdout, ensure_ascii=False, allow_nan=False)
        sys.stdout.write('\n')
    else:
        function = create if command == 'create' else _OPERATIONS[command]
        json.dump(function(**request), sys.stdout, ensure_ascii=False, allow_nan=False)
        sys.stdout.write('\n')


if __name__ == '__main__':
    main()
