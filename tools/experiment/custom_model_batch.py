"""Run user-defined Python models and analyze reproducible experiment batches.

Factories are trusted code: factory(parameters, seed) returns an object with
step() and metrics(). This module executes callbacks synchronously in-process.
"""
import copy
import csv
import json
import math
import platform
import statistics
import sys

from . import paired_metric_series as paired
from .digest import canonical, load_json, verify, wrap

MAX_RUNS = 1000
MAX_STEPS = 1_000_000
MAX_SAMPLES = 100_000
MAX_VALUE = 1e100


def _spec(spec):
    if type(spec) is not dict or set(spec) != {'model', 'revision', 'candidates', 'seeds', 'ticks'}:
        raise ValueError('invalid batch specification')
    model = paired._name(spec['model'])
    revision = paired._name(spec['revision'])
    if type(spec['candidates']) is not list or not spec['candidates']:
        raise ValueError('candidates must be nonempty')
    candidates, names = [], set()
    for row in spec['candidates']:
        if type(row) is not dict or set(row) != {'id', 'parameters'} or type(row['parameters']) is not dict:
            raise ValueError('invalid candidate')
        name = paired._name(row['id'])
        if name in names:
            raise ValueError('candidate IDs must be distinct')
        names.add(name)
        canonical(row['parameters'])
        candidates.append({'id': name, 'parameters': copy.deepcopy(row['parameters'])})
    if type(spec['seeds']) is not list or not spec['seeds']:
        raise ValueError('seeds must be nonempty')
    seeds = [paired._u64(seed) for seed in spec['seeds']]
    if len(seeds) != len(set(seeds)):
        raise ValueError('seeds must be distinct')
    if type(spec['ticks']) is not list or not spec['ticks']:
        raise ValueError('ticks must be nonempty')
    ticks = [paired._u64(tick) for tick in spec['ticks']]
    if any(int(a) >= int(b) for a, b in zip(ticks, ticks[1:])):
        raise ValueError('ticks must increase')
    runs = len(candidates) * len(seeds)
    if runs > MAX_RUNS or runs * int(ticks[-1]) > MAX_STEPS or runs * len(ticks) > MAX_SAMPLES:
        raise ValueError('batch exceeds resource limits')
    return {'model': model, 'revision': revision, 'candidates': candidates, 'seeds': seeds, 'ticks': ticks}


def _metrics(metrics):
    if type(metrics) is not dict or not metrics:
        raise ValueError('metrics must be a nonempty object')
    names = sorted(paired._name(name) for name in metrics)
    clean = {}
    for name in names:
        value = paired._numeric(metrics[name])
        if value is not None and abs(value) > MAX_VALUE:
            raise ValueError('metric exceeds supported magnitude')
        clean[name] = value
    return clean


def run(factory, spec):
    if not callable(factory):
        raise ValueError('factory must be callable')
    spec = _spec(spec)
    results, expected_names = [], None
    for candidate in spec['candidates']:
        replicas = []
        for seed in spec['seeds']:
            model = factory(copy.deepcopy(candidate['parameters']), int(seed))
            if not callable(getattr(model, 'step', None)) or not callable(getattr(model, 'metrics', None)):
                raise ValueError('model must implement step() and metrics()')
            samples, current = [], 0
            for tick in spec['ticks']:
                target = int(tick)
                while current < target:
                    model.step()
                    current += 1
                metrics = _metrics(model.metrics())
                if expected_names is None:
                    expected_names = list(metrics)
                if list(metrics) != expected_names:
                    raise ValueError('metric names differ across samples')
                samples.append({'tick': tick, 'metrics': metrics})
            replicas.append({'seed': seed, 'samples': samples})
        results.append({'id': candidate['id'], 'replicas': replicas})
    return wrap({'format_version': 1, 'kind': 'custom-model-batch',
                 'python_implementation': platform.python_implementation(), 'python_version': platform.python_version(),
                 'specification': spec, 'results': results})


def inspect(record):
    value = verify(record)
    if type(value) is not dict or set(value) != {'format_version', 'kind', 'python_implementation',
                                                  'python_version', 'specification', 'results'}:
        raise ValueError('invalid batch record')
    if type(value['format_version']) is not int or value['format_version'] != 1 or value['kind'] != 'custom-model-batch':
        raise ValueError('unsupported batch record')
    if type(value['python_implementation']) is not str or type(value['python_version']) is not str:
        raise ValueError('invalid runtime metadata')
    spec = _spec(value['specification'])
    if canonical(spec) != canonical(value['specification']):
        raise ValueError('noncanonical batch specification')
    if type(value['results']) is not list or len(value['results']) != len(spec['candidates']):
        raise ValueError('candidate results mismatch')
    metric_names = None
    for candidate, item in zip(spec['candidates'], value['results']):
        if type(item) is not dict or set(item) != {'id', 'replicas'} or item['id'] != candidate['id']:
            raise ValueError('candidate results mismatch')
        replicas, ticks, names = paired._series(item['replicas'])
        if [r['seed'] for r in replicas] != spec['seeds'] or ticks != spec['ticks']:
            raise ValueError('replica seeds or ticks differ from specification')
        for replica in replicas:
            for sample in replica['samples']:
                _metrics(sample['metrics'])
        if canonical(replicas) != canonical(item['replicas']):
            raise ValueError('noncanonical replicas')
        if metric_names is not None and metric_names != names:
            raise ValueError('metric names differ across candidates')
        metric_names = names
    return copy.deepcopy(value)


def replay(factory, record):
    value = inspect(record)
    if (value['python_implementation'], value['python_version']) != (platform.python_implementation(), platform.python_version()):
        raise ValueError('Python runtime differs')
    if canonical(run(factory, value['specification'])) != canonical(record):
        raise ValueError('batch replay differs')
    return True


def candidates(record):
    return inspect(record)['specification']['candidates']


def seeds(record):
    return inspect(record)['specification']['seeds']


def ticks(record):
    return inspect(record)['specification']['ticks']


def metric_names(record):
    value = inspect(record)
    return sorted(value['results'][0]['replicas'][0]['samples'][0]['metrics'])


def _candidate(value, candidate):
    matches = [item for item in value['results'] if item['id'] == candidate]
    if len(matches) != 1:
        raise ValueError('unknown candidate')
    return matches[0]


def replicas(record, candidate):
    return _candidate(inspect(record), candidate)['replicas']


def sample(record, candidate, seed, tick):
    value = inspect(record)
    seed, tick = paired._u64(seed), paired._u64(tick)
    for replica in _candidate(value, candidate)['replicas']:
        if replica['seed'] == seed:
            for row in replica['samples']:
                if row['tick'] == tick:
                    return copy.deepcopy(row)
    raise ValueError('unknown seed or tick')


def to_paired(record, baseline, treatment):
    value = inspect(record)
    if baseline == treatment:
        raise ValueError('baseline and treatment must differ')
    return paired.create({'model': value['specification']['model'], 'baseline_label': baseline,
                          'treatment_label': treatment, 'baseline': _candidate(value, baseline)['replicas'],
                          'treatment': _candidate(value, treatment)['replicas']})


def observations(record, candidate, metric):
    value = inspect(record)
    if metric not in value['results'][0]['replicas'][0]['samples'][0]['metrics']:
        raise ValueError('unknown metric')
    return [{'seed': replica['seed'], 'tick': sample['tick'], 'value': sample['metrics'][metric]}
            for replica in _candidate(value, candidate)['replicas'] for sample in replica['samples']]


def _columns(record, candidate, metric):
    value = inspect(record)
    item = _candidate(value, candidate)
    if metric not in item['replicas'][0]['samples'][0]['metrics']:
        raise ValueError('unknown metric')
    return [(tick, [r['samples'][i]['metrics'][metric] for r in item['replicas']])
            for i, tick in enumerate(value['specification']['ticks'])]


def _series(record, candidate, metric, op):
    result = []
    for tick, raw in _columns(record, candidate, metric):
        values = [x for x in raw if x is not None]
        result.append({'tick': tick, 'value': op(values) if values else None,
                       'valid': len(values), 'missing': len(raw)-len(values)})
    return result


def mean_series(record, candidate, metric):
    return _series(record, candidate, metric, statistics.fmean)


def median_series(record, candidate, metric):
    return _series(record, candidate, metric, statistics.median)


def min_series(record, candidate, metric):
    return _series(record, candidate, metric, min)


def max_series(record, candidate, metric):
    return _series(record, candidate, metric, max)


def stddev_series(record, candidate, metric):
    return _series(record, candidate, metric, lambda values: statistics.stdev(values) if len(values) > 1 else None)


def variance_series(record, candidate, metric):
    return _series(record, candidate, metric, lambda values: statistics.variance(values) if len(values) > 1 else None)


def standard_error_series(record, candidate, metric):
    return _series(record, candidate, metric, lambda values: statistics.stdev(values)/math.sqrt(len(values)) if len(values) > 1 else None)


def range_series(record, candidate, metric):
    return _series(record, candidate, metric, lambda values: max(values)-min(values))


def quantile_series(record, candidate, metric, probability):
    probability = paired._numeric(probability)
    if probability is None or not 0 <= probability <= 1:
        raise ValueError('probability must be between zero and one')
    def quantile(values):
        values = sorted(values)
        position = (len(values)-1)*probability
        lo, hi = math.floor(position), math.ceil(position)
        return values[lo] + (values[hi]-values[lo])*(position-lo)
    return _series(record, candidate, metric, quantile)


def missing_series(record, candidate, metric):
    return [{'tick': tick, 'valid': sum(x is not None for x in raw), 'missing': sum(x is None for x in raw)}
            for tick, raw in _columns(record, candidate, metric)]


def final_values(record, candidate, metric):
    columns = _columns(record, candidate, metric)
    seed_values = seeds(record)
    tick, values = columns[-1]
    return [{'seed': seed, 'tick': tick, 'value': value} for seed, value in zip(seed_values, values)]


def rank_final(record, metric, descending=False):
    if type(descending) is not bool:
        raise ValueError('descending must be boolean')
    value = inspect(record)
    ranked = []
    for item in value['results']:
        raw = [r['samples'][-1]['metrics'].get(metric) for r in item['replicas']]
        if metric not in item['replicas'][0]['samples'][-1]['metrics']:
            raise ValueError('unknown metric')
        # Do not silently rank candidates using different seed subsets.
        score = statistics.fmean(raw) if all(x is not None for x in raw) else None
        ranked.append({'candidate': item['id'], 'mean': score})
    ranked.sort(key=lambda row: (row['mean'] is None, (-row['mean'] if descending else row['mean']) if row['mean'] is not None else 0))
    return ranked


def compare_final(record, baseline, treatment, metric):
    value = inspect(record)
    left, right = _candidate(value, baseline), _candidate(value, treatment)
    if baseline == treatment:
        raise ValueError('baseline and treatment must differ')
    result = []
    for a, b in zip(left['replicas'], right['replicas']):
        x, y = a['samples'][-1]['metrics'], b['samples'][-1]['metrics']
        if metric not in x:
            raise ValueError('unknown metric')
        delta = y[metric] - x[metric] if x[metric] is not None and y[metric] is not None else None
        result.append({'seed': a['seed'], 'baseline': x[metric], 'treatment': y[metric], 'difference': delta})
    return result


def write_csv(record, output):
    value = inspect(record)
    writer = csv.DictWriter(output, fieldnames=('candidate', 'seed', 'tick', 'metric', 'value'), lineterminator='\n')
    writer.writeheader()
    for item in value['results']:
        for replica in item['replicas']:
            for sample in replica['samples']:
                for metric, number in sample['metrics'].items():
                    writer.writerow({'candidate': item['id'], 'seed': replica['seed'], 'tick': sample['tick'],
                                     'metric': metric, 'value': number})


def write_jsonl(record, output):
    value = inspect(record)
    for item in value['results']:
        for replica in item['replicas']:
            for sample in replica['samples']:
                output.write(json.dumps({'candidate': item['id'], 'seed': replica['seed'], **sample}, allow_nan=False) + '\n')


_NAMES = ('inspect', 'candidates', 'seeds', 'ticks', 'metric_names', 'replicas', 'sample', 'to_paired',
          'observations', 'mean_series', 'median_series', 'min_series', 'max_series', 'stddev_series',
          'variance_series', 'standard_error_series', 'range_series', 'quantile_series', 'missing_series',
          'final_values', 'rank_final', 'compare_final')
_OPERATIONS = {name.replace('_', '-'): globals()[name] for name in _NAMES}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*_OPERATIONS, 'csv', 'jsonl'):
        raise SystemExit('usage: python -m tools.experiment.custom_model_batch OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    if sys.argv[1] in ('csv', 'jsonl'):
        (write_csv if sys.argv[1] == 'csv' else write_jsonl)(request['record'], sys.stdout)
    else:
        json.dump(_OPERATIONS[sys.argv[1]](**request), sys.stdout, allow_nan=False)
        sys.stdout.write('\n')


if __name__ == '__main__':
    main()
