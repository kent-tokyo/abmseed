"""Bounded sequential experiments with scheduled Hoeffding confidence bounds.

Coverage relies on independent bounded trials and the declared data-generating
assumptions. A checksum does not authenticate or reproduce simulator code.
"""
import copy
import csv
import io
import math
import re

from .digest import canonical, verify, wrap

_U64 = 2**64 - 1
_LIMIT = 1e100
_MAX_SEEDS = 5000
_MAX_LOOKS = 1000
_MAX_ADVANCE = 1000


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'invalid {label}')
    return value


def _number(value, label):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {label}')
    try:
        x = float(value)
    except OverflowError:
        raise ValueError(f'invalid {label}') from None
    if not math.isfinite(x) or abs(x) > _LIMIT or (type(value) is int and int(x) != value):
        raise ValueError(f'invalid {label}')
    return x


def _seed(value):
    if type(value) is int:
        return str(_integer(value, 0, _U64, 'seed'))
    if not isinstance(value, str) or not re.fullmatch(r'0|[1-9][0-9]{0,19}', value):
        raise ValueError('invalid seed')
    return str(_integer(int(value), 0, _U64, 'seed'))


def _looks(plan):
    count = len(plan['seeds'])
    looks = list(range(plan['min_samples'], count + 1, plan['batch_size']))
    if not looks or looks[-1] != count:
        looks.append(count)
    if len(looks) > _MAX_LOOKS:
        raise ValueError('too many planned looks')
    return looks


def _normalize(spec):
    fields = {'model', 'parameters_a', 'parameters_b', 'seeds', 'lower', 'upper', 'alpha', 'min_samples', 'batch_size', 'stop_rule', 'target_half_width'}
    if not isinstance(spec, dict) or set(spec) != fields:
        raise ValueError('invalid plan fields')
    if not isinstance(spec['model'], str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', spec['model']):
        raise ValueError('invalid model identifier')
    a, b = spec['parameters_a'], spec['parameters_b']
    if not isinstance(a, dict) or (b is not None and not isinstance(b, dict)):
        raise ValueError('parameters must be JSON objects')
    if len(canonical(a)) > 16_384 or (b is not None and len(canonical(b)) > 16_384):
        raise ValueError('parameters too large')
    seeds = spec['seeds']
    if not isinstance(seeds, list) or not 1 <= len(seeds) <= _MAX_SEEDS:
        raise ValueError('invalid seeds')
    seeds = [_seed(x) for x in seeds]
    if len(set(seeds)) != len(seeds):
        raise ValueError('duplicate seeds')
    lower, upper = _number(spec['lower'], 'lower'), _number(spec['upper'], 'upper')
    if lower >= upper:
        raise ValueError('lower must be less than upper')
    alpha = _number(spec['alpha'], 'alpha')
    if not 0 < alpha < 1:
        raise ValueError('alpha must be between zero and one')
    minimum = _integer(spec['min_samples'], 1, len(seeds), 'min_samples')
    batch = _integer(spec['batch_size'], 1, len(seeds), 'batch_size')
    rule = spec['stop_rule']
    if rule not in ('budget', 'precision', 'exclude_zero', 'either'):
        raise ValueError('invalid stop rule')
    if b is None and rule in ('exclude_zero', 'either'):
        raise ValueError('sign stopping requires paired scenarios')
    target = spec['target_half_width']
    if rule in ('precision', 'either'):
        target = _number(target, 'target_half_width')
        if target <= 0:
            raise ValueError('target_half_width must be positive')
    elif target is not None:
        raise ValueError('target_half_width is only used by precision stopping')
    plan = {'model': spec['model'], 'parameters_a': copy.deepcopy(a), 'parameters_b': copy.deepcopy(b),
            'seeds': seeds, 'lower': lower, 'upper': upper, 'alpha': alpha,
            'min_samples': minimum, 'batch_size': batch, 'stop_rule': rule, 'target_half_width': target}
    _looks(plan)
    return plan


def create_plan(spec):
    """Validate the precommitted seed order, bounds and stopping rule."""
    return wrap({'kind': 'anytime-experiment-plan', 'version': 1, 'spec': _normalize(spec)})


def inspect_plan(plan):
    data = verify(plan)
    if not isinstance(data, dict) or set(data) != {'kind', 'version', 'spec'} or data['kind'] != 'anytime-experiment-plan' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid plan')
    clean = _normalize(data['spec'])
    if canonical(clean) != canonical(data['spec']):
        raise ValueError('noncanonical plan')
    return copy.deepcopy(data)


def planned_looks(plan):
    return _looks(inspect_plan(plan)['spec'])


def create_checkpoint(plan):
    inspect_plan(plan)
    return wrap({'kind': 'anytime-experiment-run', 'version': 1, 'plan': copy.deepcopy(plan), 'samples': []})


def _score(spec, samples, look_index):
    paired = spec['parameters_b'] is not None
    values = [row['b'] - row['a'] if paired else row['a'] for row in samples]
    n = len(values)
    mean = math.fsum(values) / n
    lower = spec['lower'] - spec['upper'] if paired else spec['lower']
    upper = spec['upper'] - spec['lower'] if paired else spec['upper']
    # alpha_j = alpha / (j * (j + 1)); sum_j alpha_j <= alpha.
    # Compute its logarithm directly to avoid underflow for small alpha.
    log_factor = math.log(2) - math.log(spec['alpha']) + math.log(look_index) + math.log(look_index + 1)
    radius = (upper - lower) * math.sqrt(log_factor / (2 * n))
    lo = max(lower, math.nextafter(mean - radius, -math.inf))
    hi = min(upper, math.nextafter(mean + radius, math.inf))
    half_width = (hi - lo) / 2
    rule = spec['stop_rule']
    precision = rule in ('precision', 'either') and half_width <= spec['target_half_width']
    excludes = rule in ('exclude_zero', 'either') and (lo > 0 or hi < 0)
    reason = 'precision' if precision else 'exclude_zero' if excludes else None
    return {'look': look_index, 'samples': n, 'mean': mean, 'lower': lo, 'upper': hi,
            'half_width': half_width, 'excludes_zero': lo > 0 or hi < 0, 'stop': reason}


def _status(spec, samples):
    look_sizes = _looks(spec)
    completed = []
    for index, n in enumerate(look_sizes, 1):
        if n > len(samples):
            break
        row = _score(spec, samples[:n], index)
        completed.append(row)
        if row['stop']:
            if n != len(samples):
                raise ValueError('samples continue after stopping')
            return {'status': row['stop'], 'looks': completed, 'next_look': None}
    status = 'budget' if len(samples) == len(spec['seeds']) else 'running'
    next_look = next((n for n in look_sizes if n > len(samples)), None)
    return {'status': status, 'looks': completed, 'next_look': next_look}


def inspect_checkpoint(checkpoint):
    data = verify(checkpoint)
    if not isinstance(data, dict) or set(data) != {'kind', 'version', 'plan', 'samples'} or data['kind'] != 'anytime-experiment-run' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid checkpoint')
    spec = inspect_plan(data['plan'])['spec']
    samples = data['samples']
    if not isinstance(samples, list) or len(samples) > len(spec['seeds']):
        raise ValueError('invalid samples')
    for index, row in enumerate(samples):
        if not isinstance(row, dict) or set(row) != {'seed', 'a', 'b'} or row['seed'] != spec['seeds'][index]:
            raise ValueError('invalid sample')
        if type(row['a']) is not float or not spec['lower'] <= _number(row['a'], 'a') <= spec['upper']:
            raise ValueError('sample outside declared bounds')
        if spec['parameters_b'] is None:
            if row['b'] is not None:
                raise ValueError('unexpected paired sample')
        elif type(row['b']) is not float or not spec['lower'] <= _number(row['b'], 'b') <= spec['upper']:
            raise ValueError('sample outside declared bounds')
    _status(spec, samples)
    return copy.deepcopy(data)


def report(checkpoint):
    data = inspect_checkpoint(checkpoint)
    spec = inspect_plan(data['plan'])['spec']
    return {'samples': len(data['samples']), 'paired': spec['parameters_b'] is not None,
            **_status(spec, data['samples'])}


def advance(checkpoint, simulator, max_additional):
    """Run up to max_additional trials, stopping only at scheduled looks.

    Simulator signature: simulator(parameters, seed) -> bounded finite number.
    A and B use the same seed in paired mode. The checkpoint is not modified.
    """
    data = inspect_checkpoint(checkpoint)
    spec = inspect_plan(data['plan'])['spec']
    max_additional = _integer(max_additional, 0, _MAX_ADVANCE, 'max_additional')
    status = _status(spec, data['samples'])
    if status['status'] != 'running':
        return copy.deepcopy(checkpoint)
    look_sizes = _looks(spec)
    indices = {n: i for i, n in enumerate(look_sizes, 1)}
    for _ in range(min(max_additional, len(spec['seeds']) - len(data['samples']))):
        seed = spec['seeds'][len(data['samples'])]
        a = _number(simulator(copy.deepcopy(spec['parameters_a']), int(seed)), 'simulation result')
        if not spec['lower'] <= a <= spec['upper']:
            raise ValueError('simulation result outside declared bounds')
        b = None
        if spec['parameters_b'] is not None:
            b = _number(simulator(copy.deepcopy(spec['parameters_b']), int(seed)), 'simulation result')
            if not spec['lower'] <= b <= spec['upper']:
                raise ValueError('simulation result outside declared bounds')
        data['samples'].append({'seed': seed, 'a': a, 'b': b})
        n = len(data['samples'])
        if n in indices and _score(spec, data['samples'], indices[n])['stop']:
            break
    return wrap(data)


def replay(checkpoint, simulator):
    """Rerun recorded seeds and compare each result; source is not verified."""
    data = inspect_checkpoint(checkpoint)
    spec = inspect_plan(data['plan'])['spec']
    for row in data['samples']:
        seed = int(row['seed'])
        a = _number(simulator(copy.deepcopy(spec['parameters_a']), seed), 'simulation result')
        b = None if spec['parameters_b'] is None else _number(simulator(copy.deepcopy(spec['parameters_b']), seed), 'simulation result')
        if a != row['a'] or b != row['b']:
            return False
    return True


def samples_csv(checkpoint):
    data = inspect_checkpoint(checkpoint)
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['seed', 'a', 'b', 'difference_b_minus_a'])
    for row in data['samples']:
        writer.writerow([row['seed'], row['a'], row['b'], None if row['b'] is None else row['b'] - row['a']])
    return stream.getvalue()


def looks_csv(checkpoint):
    fields = ['look', 'samples', 'mean', 'lower', 'upper', 'half_width', 'excludes_zero', 'stop']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(report(checkpoint)['looks'])
    return stream.getvalue()
