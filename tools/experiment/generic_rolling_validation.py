"""Rolling-origin validation for models with step() and metrics() methods.

Artifacts use SHA-256 for accidental-corruption detection, not authentication.
"""
import copy
import csv
import io
import math
import platform
import re

from tools.experiment.digest import canonical, verify, wrap

_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
_MAX_STEPS = 2_000_000
_MAX_SAMPLES = 100_000


def _name(value):
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise ValueError('invalid identifier')
    return value


def _int(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('integer out of range')
    return value


def _number(value, bound=1e100):
    if type(value) not in (int, float):
        raise ValueError('expected a number')
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError('number out of range') from exc
    if not math.isfinite(result) or abs(result) > bound or (type(value) is int and int(result) != value):
        raise ValueError('number out of range or not exactly representable')
    return result


def _seeds(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 32:
        raise ValueError('expected 1 to 32 seeds')
    result = []
    for value in values:
        if type(value) is int:
            seed = _int(value, 0, 2**64 - 1)
        elif isinstance(value, str) and re.fullmatch(r'0|[1-9][0-9]{0,19}', value):
            seed = _int(int(value), 0, 2**64 - 1)
        else:
            raise ValueError('invalid seed')
        result.append(str(seed))
    if len(set(result)) != len(result):
        raise ValueError('duplicate seed')
    return result


def _normalize(spec):
    keys = {'model', 'revision', 'candidates', 'observations', 'initial_train', 'horizon', 'step', 'train_seeds', 'validation_seeds'}
    if not isinstance(spec, dict) or set(spec) != keys:
        raise ValueError('invalid specification fields')
    model, revision = _name(spec['model']), _name(spec['revision'])
    candidates = spec['candidates']
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 64:
        raise ValueError('expected 1 to 64 candidates')
    clean_candidates = []
    for item in candidates:
        if not isinstance(item, dict) or set(item) != {'id', 'parameters'} or not isinstance(item['parameters'], dict):
            raise ValueError('invalid candidate')
        if len(canonical(item['parameters'])) > 16_384:
            raise ValueError('parameters too large')
        clean_candidates.append({'id': _name(item['id']), 'parameters': copy.deepcopy(item['parameters'])})
    if len({c['id'] for c in clean_candidates}) != len(clean_candidates):
        raise ValueError('duplicate candidate')
    observations = spec['observations']
    if not isinstance(observations, list) or not 1 <= len(observations) <= 1000:
        raise ValueError('expected 1 to 1000 observations')
    clean_obs = []
    for row in observations:
        if not isinstance(row, dict) or set(row) not in ({'tick', 'metric', 'value'}, {'tick', 'metric', 'value', 'weight'}):
            raise ValueError('invalid observation')
        weight = _number(row.get('weight', 1), 1e6)
        if weight < 1e-100:
            raise ValueError('weight must be at least 1e-100')
        clean_obs.append({'tick': _int(row['tick'], 0, 10_000), 'metric': _name(row['metric']), 'value': _number(row['value']), 'weight': weight})
    clean_obs.sort(key=lambda r: (r['tick'], r['metric']))
    if len({(r['tick'], r['metric']) for r in clean_obs}) != len(clean_obs):
        raise ValueError('duplicate observation')
    if len({r['metric'] for r in clean_obs}) > 16:
        raise ValueError('too many metrics')
    initial = _int(spec['initial_train'], 1, 1000)
    horizon = _int(spec['horizon'], 1, 1000)
    step = _int(spec['step'], horizon, 1000)
    train, validation = _seeds(spec['train_seeds']), _seeds(spec['validation_seeds'])
    if set(train) & set(validation):
        raise ValueError('training and validation seeds must be disjoint')
    return {'model': model, 'revision': revision, 'candidates': clean_candidates, 'observations': clean_obs, 'initial_train': initial, 'horizon': horizon, 'step': step, 'train_seeds': train, 'validation_seeds': validation}


def _folds(spec):
    ticks = sorted({r['tick'] for r in spec['observations']})
    result = []
    steps = samples = 0
    for start in range(spec['initial_train'], len(ticks) - spec['horizon'] + 1, spec['step']):
        train, validation = ticks[:start], ticks[start:start + spec['horizon']]
        train_count = sum(r['tick'] in train for r in spec['observations'])
        val_count = sum(r['tick'] in validation for r in spec['observations'])
        steps += len(spec['candidates']) * len(spec['train_seeds']) * train[-1] + len(spec['validation_seeds']) * validation[-1]
        samples += len(spec['candidates']) * len(spec['train_seeds']) * train_count + len(spec['validation_seeds']) * val_count
        result.append({'index': len(result), 'train_ticks': train, 'validation_ticks': validation})
        if len(result) > 100 or steps > _MAX_STEPS or samples > _MAX_SAMPLES:
            raise ValueError('validation exceeds resource limits')
    if not result:
        raise ValueError('no complete validation fold')
    return result


def create_plan(spec):
    """Normalize a specification and preflight its resource requirements."""
    spec = _normalize(spec)
    return wrap({'kind': 'generic-rolling-plan', 'version': 1, 'spec': spec, 'folds': _folds(spec)})


def inspect_plan(plan):
    payload = verify(plan)
    if not isinstance(payload, dict) or set(payload) != {'kind', 'version', 'spec', 'folds'} or payload['kind'] != 'generic-rolling-plan' or type(payload['version']) is not int or payload['version'] != 1:
        raise ValueError('invalid plan')
    spec = _normalize(payload['spec'])
    if canonical(spec) != canonical(payload['spec']) or canonical(_folds(spec)) != canonical(payload['folds']):
        raise ValueError('noncanonical plan')
    return copy.deepcopy(payload)


def plan_folds(plan): return inspect_plan(plan)['folds']
def plan_observations(plan): return inspect_plan(plan)['spec']['observations']
def plan_candidates(plan): return inspect_plan(plan)['spec']['candidates']


def _rows(spec, ticks):
    return [r for r in spec['observations'] if r['tick'] in ticks]


def _simulate(factory, candidate, seeds, observations):
    result = [{'tick': r['tick'], 'metric': r['metric'], 'replicas': []} for r in observations]
    for seed in seeds:
        model = factory(copy.deepcopy(candidate['parameters']), int(seed))
        tick = 0
        cached_tick = None
        for row, output in zip(observations, result):
            while tick < row['tick']:
                model.step()
                tick += 1
            if cached_tick != tick:
                metrics = model.metrics()
                if not isinstance(metrics, dict):
                    raise ValueError('metrics must return a dictionary')
                cached_tick = tick
            if row['metric'] not in metrics:
                raise ValueError('missing metric')
            value = metrics[row['metric']]
            output['replicas'].append(None if value is None else _number(value))
    return result


def _derived(observations, predictions, candidate, fold):
    result = []
    for obs, prediction in zip(observations, predictions):
        replicas = prediction['replicas']
        valid = [x for x in replicas if x is not None]
        mean = math.fsum(valid) / len(valid) if len(valid) == len(replicas) else None
        result.append({'fold': fold, 'candidate': candidate, 'tick': obs['tick'], 'metric': obs['metric'], 'observed': obs['value'], 'weight': obs['weight'], 'prediction': mean, 'residual': None if mean is None else mean - obs['value'], 'valid_seeds': len(valid), 'total_seeds': len(replicas)})
    return result


def _score(rows):
    missing = sum(r['residual'] is None for r in rows)
    score = None if missing or not rows else math.fsum(r['weight'] * abs(r['residual']) for r in rows) / math.fsum(r['weight'] for r in rows)
    return {'score': score, 'complete': bool(rows) and not missing, 'observations': len(rows), 'missing': missing}


def run(plan, factory):
    """Fit each expanding window, then evaluate its selected candidate."""
    info = inspect_plan(plan)
    spec = info['spec']
    output = []
    for split in info['folds']:
        train_obs = _rows(spec, split['train_ticks'])
        training = []
        scores = []
        for candidate in spec['candidates']:
            predictions = _simulate(factory, candidate, spec['train_seeds'], train_obs)
            training.append({'candidate': candidate['id'], 'predictions': predictions})
            scores.append(_score(_derived(train_obs, predictions, candidate['id'], split['index']))['score'])
        eligible = [(score, index) for index, score in enumerate(scores) if score is not None]
        if not eligible:
            raise ValueError('no candidate has complete training predictions')
        chosen = spec['candidates'][min(eligible)[1]]
        validation = _simulate(factory, chosen, spec['validation_seeds'], _rows(spec, split['validation_ticks']))
        output.append({'index': split['index'], 'training': training, 'selected': chosen['id'], 'validation': validation})
    return wrap({'kind': 'generic-rolling-run', 'version': 1, 'plan': copy.deepcopy(plan), 'runtime': {'python': platform.python_version(), 'implementation': platform.python_implementation()}, 'folds': output})


def _check_predictions(predictions, obs, seeds):
    if not isinstance(predictions, list) or len(predictions) != len(obs):
        raise ValueError('invalid prediction rows')
    for row, expected in zip(predictions, obs):
        if not isinstance(row, dict) or set(row) != {'tick', 'metric', 'replicas'} or type(row['tick']) is not int or row['tick'] != expected['tick'] or row['metric'] != expected['metric'] or not isinstance(row['replicas'], list) or len(row['replicas']) != len(seeds):
            raise ValueError('invalid prediction row')
        for value in row['replicas']:
            if value is not None and (type(value) is not float or _number(value) != value):
                raise ValueError('invalid prediction value')


def inspect_run(record):
    payload = verify(record)
    if not isinstance(payload, dict) or set(payload) != {'kind', 'version', 'plan', 'runtime', 'folds'} or payload['kind'] != 'generic-rolling-run' or type(payload['version']) is not int or payload['version'] != 1:
        raise ValueError('invalid run')
    runtime = payload['runtime']
    if not isinstance(runtime, dict) or set(runtime) != {'python', 'implementation'} or any(not isinstance(v, str) or not v for v in runtime.values()):
        raise ValueError('invalid runtime')
    plan = inspect_plan(payload['plan'])
    spec = plan['spec']
    if not isinstance(payload['folds'], list) or len(payload['folds']) != len(plan['folds']):
        raise ValueError('invalid folds')
    for actual, split in zip(payload['folds'], plan['folds']):
        if not isinstance(actual, dict) or set(actual) != {'index', 'training', 'selected', 'validation'} or type(actual['index']) is not int or actual['index'] != split['index'] or not isinstance(actual['training'], list) or len(actual['training']) != len(spec['candidates']):
            raise ValueError('invalid fold')
        obs = _rows(spec, split['train_ticks'])
        scores = []
        for result, candidate in zip(actual['training'], spec['candidates']):
            if not isinstance(result, dict) or set(result) != {'candidate', 'predictions'} or result['candidate'] != candidate['id']:
                raise ValueError('invalid candidate result')
            _check_predictions(result['predictions'], obs, spec['train_seeds'])
            scores.append(_score(_derived(obs, result['predictions'], candidate['id'], split['index']))['score'])
        eligible = [(score, i) for i, score in enumerate(scores) if score is not None]
        if not eligible or actual['selected'] != spec['candidates'][min(eligible)[1]]['id']:
            raise ValueError('invalid candidate selection')
        _check_predictions(actual['validation'], _rows(spec, split['validation_ticks']), spec['validation_seeds'])
    return copy.deepcopy(payload)


def replay(record, factory):
    payload = inspect_run(record)
    if payload['runtime'] != {'python': platform.python_version(), 'implementation': platform.python_implementation()}:
        raise ValueError('runtime differs from recorded runtime')
    return canonical(run(payload['plan'], factory)) == canonical(record)


def folds(record): return inspect_run(record)['folds']


def fold(record, index):
    items = folds(record)
    return items[_int(index, 0, len(items) - 1)]


def selections(record):
    return [{'fold': f['index'], 'candidate': f['selected']} for f in folds(record)]


def training_predictions(record, index, candidate):
    payload = inspect_run(record)
    plan = inspect_plan(payload['plan'])
    index = _int(index, 0, len(payload['folds']) - 1)
    result = next((r for r in payload['folds'][index]['training'] if r['candidate'] == candidate), None)
    if result is None:
        raise ValueError('unknown candidate')
    return _derived(_rows(plan['spec'], plan['folds'][index]['train_ticks']), result['predictions'], candidate, index)


def validation_predictions(record):
    payload = inspect_run(record)
    plan = inspect_plan(payload['plan'])
    return [row for actual, split in zip(payload['folds'], plan['folds']) for row in _derived(_rows(plan['spec'], split['validation_ticks']), actual['validation'], actual['selected'], actual['index'])]


def training_scores(record, index):
    return [{'candidate': item['candidate'], **_score(training_predictions(record, index, item['candidate']))} for item in fold(record, index)['training']]


def validation_scores(record):
    rows = validation_predictions(record)
    return [{'fold': item['fold'], 'candidate': item['candidate'], **_score([r for r in rows if r['fold'] == item['fold']])} for item in selections(record)]


def overall_score(record): return _score(validation_predictions(record))


def metric_scores(record):
    rows = validation_predictions(record)
    return [{'metric': metric, **_score([r for r in rows if r['metric'] == metric])} for metric in sorted({r['metric'] for r in rows})]


def missing_predictions(record): return [r for r in validation_predictions(record) if r['prediction'] is None]


def largest_residuals(record, limit=10):
    limit = _int(limit, 1, 1000)
    return sorted((r for r in validation_predictions(record) if r['residual'] is not None), key=lambda r: -abs(r['residual']))[:limit]


def compare_candidates(record, left, right):
    result = []
    for item in selections(record):
        scores = {s['candidate']: s['score'] for s in training_scores(record, item['fold'])}
        if left not in scores or right not in scores:
            raise ValueError('unknown candidate')
        a, b = scores[left], scores[right]
        result.append({'fold': item['fold'], 'left': left, 'right': right, 'difference': None if a is None or b is None else a - b})
    return result


def _csv(rows, fields):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


_ROW_FIELDS = ['fold', 'candidate', 'tick', 'metric', 'observed', 'weight', 'prediction', 'residual', 'valid_seeds', 'total_seeds']


def training_csv(record, index):
    rows = [row for result in fold(record, index)['training'] for row in training_predictions(record, index, result['candidate'])]
    return _csv(rows, _ROW_FIELDS)


def validation_csv(record): return _csv(validation_predictions(record), _ROW_FIELDS)
def fold_scores_csv(record): return _csv(validation_scores(record), ['fold', 'candidate', 'score', 'complete', 'observations', 'missing'])


def describe(record):
    payload = inspect_run(record)
    plan = inspect_plan(payload['plan'])
    return {'model': plan['spec']['model'], 'revision': plan['spec']['revision'], 'folds': len(plan['folds']), 'candidates': len(plan['spec']['candidates']), 'overall': overall_score(record)}
