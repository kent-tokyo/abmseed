"""Checkpoint, branch and replay trusted custom Python models.

Model factories execute in-process; checkpoint state must include all RNG and
other state needed to continue. Digests detect changes, not malicious authors.
"""
import copy
import csv
import json
import math
import os
import platform
import sys
import tempfile

from . import paired_metric_series as paired
from .digest import canonical, load_json, verify, wrap

MAX_FRAMES = 10_001
MAX_RECORD_BYTES = 10_000_000
MAX_VALUE = 1e100


def _spec(spec):
    if type(spec) is not dict or set(spec) != {'model', 'revision', 'seed', 'parameters'}:
        raise ValueError('invalid model specification')
    if type(spec['parameters']) is not dict:
        raise ValueError('parameters must be an object')
    canonical(spec['parameters'])
    return {'model': paired._name(spec['model']), 'revision': paired._name(spec['revision']),
            'seed': paired._u64(spec['seed']), 'parameters': copy.deepcopy(spec['parameters'])}


def _metrics(metrics):
    if type(metrics) is not dict or not metrics:
        raise ValueError('metrics must be a nonempty object')
    result = {}
    for name in sorted(paired._name(key) for key in metrics):
        value = paired._numeric(metrics[name])
        if value is not None and abs(value) > MAX_VALUE:
            raise ValueError('metric exceeds supported magnitude')
        result[name] = value
    return result


def _capture(model, tick):
    state = model.dump_state()
    canonical(state)
    return {'tick': str(tick), 'state': copy.deepcopy(state), 'metrics': _metrics(model.metrics())}


def _model(factory, spec):
    if not callable(factory):
        raise ValueError('factory must be callable')
    model = factory(copy.deepcopy(spec['parameters']), int(spec['seed']))
    for method in ('step', 'metrics', 'dump_state', 'load_state'):
        if not callable(getattr(model, method, None)):
            raise ValueError(f'model must implement {method}()')
    return model


def _wrap(value):
    if len(canonical(value)) > MAX_RECORD_BYTES:
        raise ValueError('checkpoint exceeds size limit')
    return wrap(value)


def create(factory, spec):
    spec = _spec(spec)
    model = _model(factory, spec)
    return _wrap({'format_version': 1, 'kind': 'custom-model-checkpoint',
                  'python_implementation': platform.python_implementation(), 'python_version': platform.python_version(),
                  'specification': spec, 'parent': None, 'frames': [_capture(model, 0)]})


def inspect(record):
    value = verify(record)
    if type(value) is not dict or set(value) != {'format_version', 'kind', 'python_implementation', 'python_version',
                                                  'specification', 'parent', 'frames'}:
        raise ValueError('invalid checkpoint fields')
    if type(value['format_version']) is not int or value['format_version'] != 1 or value['kind'] != 'custom-model-checkpoint':
        raise ValueError('unsupported checkpoint format')
    if type(value['python_implementation']) is not str or type(value['python_version']) is not str:
        raise ValueError('invalid runtime metadata')
    if canonical(_spec(value['specification'])) != canonical(value['specification']):
        raise ValueError('noncanonical model specification')
    frames = value['frames']
    if type(frames) is not list or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError('invalid frame count')
    parent = value['parent']
    if parent is not None:
        if type(parent) is not dict or set(parent) != {'digest', 'tick'}:
            raise ValueError('invalid parent reference')
        digest = parent['digest']
        if type(digest) is not str or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('invalid parent digest')
        if paired._u64(parent['tick']) != parent['tick']:
            raise ValueError('invalid parent tick')
    first = paired._u64(frames[0].get('tick')) if type(frames[0]) is dict else None
    if first is None or (parent is None and first != '0') or (parent is not None and first != parent['tick']):
        raise ValueError('initial tick does not match parent')
    names = None
    for offset, frame in enumerate(frames):
        if type(frame) is not dict or set(frame) != {'tick', 'state', 'metrics'}:
            raise ValueError('invalid frame')
        if paired._u64(frame['tick']) != frame['tick'] or int(frame['tick']) != int(first)+offset:
            raise ValueError('frame ticks must be consecutive')
        canonical(frame['state'])
        metrics = _metrics(frame['metrics'])
        if canonical(metrics) != canonical(frame['metrics']):
            raise ValueError('noncanonical metrics')
        if names is not None and names != list(metrics):
            raise ValueError('metric names differ between frames')
        names = list(metrics)
    if len(canonical(value)) > MAX_RECORD_BYTES:
        raise ValueError('checkpoint exceeds size limit')
    return copy.deepcopy(value)


def _runtime(value):
    if (value['python_implementation'], value['python_version']) != (platform.python_implementation(), platform.python_version()):
        raise ValueError('Python runtime differs')


def _restore(factory, value, frame):
    model = _model(factory, value['specification'])
    model.load_state(copy.deepcopy(frame['state']))
    if canonical(_capture(model, int(frame['tick']))) != canonical(frame):
        raise ValueError('model state restoration differs')
    return model


def replay(factory, record):
    value = inspect(record)
    _runtime(value)
    frames = value['frames']
    if value['parent'] is None:
        model = _model(factory, value['specification'])
        if canonical(_capture(model, 0)) != canonical(frames[0]):
            raise ValueError('initial state differs')
    else:
        model = _restore(factory, value, frames[0])
    for expected in frames[1:]:
        model.step()
        if canonical(_capture(model, int(expected['tick']))) != canonical(expected):
            raise ValueError('checkpoint replay differs')
    return True


def advance(factory, record, steps):
    value = inspect(record)
    _runtime(value)
    if type(steps) is not int or steps < 0 or len(value['frames'])+steps > MAX_FRAMES:
        raise ValueError('steps exceed checkpoint frame limit')
    tick = int(value['frames'][-1]['tick'])
    if tick + steps >= 2**64:
        raise ValueError('tick exceeds u64')
    model = _restore(factory, value, value['frames'][-1])
    names = list(value['frames'][0]['metrics'])
    size = len(canonical(value))
    for _ in range(steps):
        model.step()
        tick += 1
        frame = _capture(model, tick)
        if list(frame['metrics']) != names:
            raise ValueError('metric names differ between frames')
        size += len(canonical(frame)) + 1  # comma plus the new frame
        if size > MAX_RECORD_BYTES:
            raise ValueError('checkpoint exceeds size limit')
        value['frames'].append(frame)
    return _wrap(value)


def fork(record, tick):
    value = inspect(record)
    tick = paired._u64(tick)
    matches = [frame for frame in value['frames'] if frame['tick'] == tick]
    if not matches:
        raise ValueError('tick is not present')
    value['parent'] = {'digest': record['digest'], 'tick': tick}
    value['frames'] = [copy.deepcopy(matches[0])]
    return _wrap(value)


def branch(factory, record, tick, parameters):
    """Fork with new parameters, loading the selected state into the new model."""
    value = inspect(fork(record, tick))
    _runtime(value)
    if type(parameters) is not dict:
        raise ValueError('parameters must be an object')
    value['specification']['parameters'] = copy.deepcopy(parameters)
    value['specification'] = _spec(value['specification'])
    model = _model(factory, value['specification'])
    source = value['frames'][0]
    model.load_state(copy.deepcopy(source['state']))
    captured = _capture(model, int(source['tick']))
    if canonical(captured['state']) != canonical(source['state']):
        raise ValueError('branch state restoration differs')
    value['frames'] = [captured]
    return _wrap(value)


def frames(record):
    return inspect(record)['frames']


def current(record):
    return frames(record)[-1]


def frame_at(record, tick):
    tick = paired._u64(tick)
    for frame in frames(record):
        if frame['tick'] == tick:
            return frame
    raise ValueError('tick is not present')


def ticks(record):
    return [frame['tick'] for frame in frames(record)]


def states(record):
    return [{'tick': frame['tick'], 'state': frame['state']} for frame in frames(record)]


def metric_names(record):
    return sorted(frames(record)[0]['metrics'])


def series(record, metric):
    rows = frames(record)
    if metric not in rows[0]['metrics']:
        raise ValueError('unknown metric')
    return [{'tick': row['tick'], 'value': row['metrics'][metric]} for row in rows]


def changes(record, metric):
    rows = series(record, metric)
    result = []
    for a, b in zip(rows, rows[1:]):
        x, y = a['value'], b['value']
        if x != y:
            result.append({'tick': b['tick'], 'previous': x, 'value': y})
    return result


def first_change(record, metric):
    rows = changes(record, metric)
    return rows[0] if rows else None


def last_change(record, metric):
    rows = changes(record, metric)
    return rows[-1] if rows else None


def summary(record):
    value = inspect(record)
    return {'model': value['specification']['model'], 'revision': value['specification']['revision'],
            'seed': value['specification']['seed'], 'first_tick': value['frames'][0]['tick'],
            'last_tick': value['frames'][-1]['tick'], 'frames': len(value['frames']),
            'parent': value['parent'], 'metrics': value['frames'][-1]['metrics']}


def compare(left, right):
    a, b = inspect(left), inspect(right)
    if a['specification']['model'] != b['specification']['model'] or a['specification']['revision'] != b['specification']['revision']:
        raise ValueError('models or revisions differ')
    if a['specification']['seed'] != b['specification']['seed']:
        raise ValueError('seeds differ')
    if a['frames'][-1]['tick'] != b['frames'][-1]['tick']:
        raise ValueError('final ticks differ')
    x, y = a['frames'][-1]['metrics'], b['frames'][-1]['metrics']
    if set(x) != set(y):
        raise ValueError('metric names differ')
    return {'tick': a['frames'][-1]['tick'], 'state_equal': canonical(a['frames'][-1]['state']) == canonical(b['frames'][-1]['state']),
            'metrics': {name: {'left': x[name], 'right': y[name],
                        'difference': y[name]-x[name] if x[name] is not None and y[name] is not None else None} for name in x}}


def first_difference(left, right):
    a, b = inspect(left), inspect(right)
    if a['specification']['model'] != b['specification']['model'] or a['specification']['revision'] != b['specification']['revision'] or a['specification']['seed'] != b['specification']['seed']:
        raise ValueError('models, revisions or seeds differ')
    bframes = {frame['tick']: frame for frame in b['frames']}
    if not any(frame['tick'] in bframes for frame in a['frames']):
        raise ValueError('checkpoints have no overlapping ticks')
    for frame in a['frames']:
        other = bframes.get(frame['tick'])
        if other is not None and (canonical(frame['state']) != canonical(other['state']) or canonical(frame['metrics']) != canonical(other['metrics'])):
            return {'tick': frame['tick'], 'left': frame, 'right': other}
    return None


def save(path, record, overwrite=False):
    if type(overwrite) is not bool:
        raise ValueError('overwrite must be boolean')
    inspect(record)
    directory, temp = os.path.dirname(os.path.abspath(path)), None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=directory, prefix='.model-checkpoint-', delete=False) as stream:
            temp = stream.name
            stream.write(canonical(record) + b'\n')
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temp, path)
            temp = None
        else:
            os.link(temp, path)
    finally:
        if temp is not None:
            os.unlink(temp)


def load(path):
    with open(path, encoding='utf-8') as stream:
        record = load_json(stream)
    inspect(record)
    return record


def resume_file(factory, path, steps):
    result = advance(factory, load(path), steps)
    save(path, result, overwrite=True)
    return result


def write_csv(record, output):
    writer = csv.DictWriter(output, fieldnames=('tick', 'metric', 'value'), lineterminator='\n')
    writer.writeheader()
    for frame in frames(record):
        for name, value in frame['metrics'].items():
            writer.writerow({'tick': frame['tick'], 'metric': name, 'value': value})


def write_jsonl(record, output):
    for frame in frames(record):
        output.write(json.dumps(frame, ensure_ascii=False, allow_nan=False)+'\n')


_NAMES = ('inspect', 'frames', 'current', 'frame_at', 'ticks', 'states', 'metric_names', 'series', 'changes',
          'first_change', 'last_change', 'summary', 'compare', 'first_difference', 'fork')
_OPERATIONS = {name.replace('_', '-'): globals()[name] for name in _NAMES}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*_OPERATIONS, 'csv', 'jsonl', 'load'):
        raise SystemExit('usage: python -m tools.experiment.custom_model_checkpoint OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    command = sys.argv[1]
    if command in ('csv', 'jsonl'):
        (write_csv if command == 'csv' else write_jsonl)(request['record'], sys.stdout)
    else:
        result = load(**request) if command == 'load' else _OPERATIONS[command](**request)
        json.dump(result, sys.stdout, ensure_ascii=False, allow_nan=False)
        sys.stdout.write('\n')


if __name__ == '__main__':
    main()
