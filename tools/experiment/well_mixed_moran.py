"""Two-strategy, well-mixed Moran birth-death experiments.

The finite population excludes self-interactions. Random draws are keyed by
(seed, tick), allowing a checkpoint to resume without storing RNG state.
"""
import copy
import csv
import hashlib
import io
import math
import re
import struct

from .digest import canonical, verify, wrap

_MAX_STEPS = 100_000
_MAX_BATCH_STEPS = 500_000
_U64 = 2**64 - 1


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'invalid {label}')
    return value


def _number(value, low, high, label):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {label}')
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f'invalid {label}') from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f'invalid {label}')
    return number


def _seed(value):
    if type(value) is int:
        return str(_integer(value, 0, _U64, 'seed'))
    if not isinstance(value, str) or not re.fullmatch(r'0|[1-9][0-9]{0,19}', value):
        raise ValueError('invalid seed')
    return str(_integer(int(value), 0, _U64, 'seed'))


def model(population, payoff, intensity=1, mutation=0):
    """Validate a symmetric 2x2 game and Moran process parameters.

    Rows represent the focal type, columns the opponent (A first, then B).
    Fitness is exp(intensity * mean payoff); mutation flips offspring type.
    """
    n = _integer(population, 2, 1000, 'population')
    if not isinstance(payoff, (list, tuple)) or len(payoff) != 2 or any(not isinstance(row, (list, tuple)) or len(row) != 2 for row in payoff):
        raise ValueError('payoff must be a 2x2 matrix')
    matrix = [[_number(x, -1e6, 1e6, 'payoff') for x in row] for row in payoff]
    return {'population': n, 'payoff': matrix,
            'intensity': _number(intensity, 0, 100, 'intensity'),
            'mutation': _number(mutation, 0, .5, 'mutation')}


def _model(value):
    if not isinstance(value, dict) or set(value) != {'population', 'payoff', 'intensity', 'mutation'}:
        raise ValueError('invalid model')
    result = model(value['population'], value['payoff'], value['intensity'], value['mutation'])
    if canonical(result) != canonical(value):
        raise ValueError('model must be canonical; use model()')
    return result


def payoffs(config, count):
    """Mean payoffs for present types; absent-type payoffs are None."""
    cfg = _model(config)
    n = cfg['population']
    k = _integer(count, 0, n, 'count')
    a, b = cfg['payoff']
    return {'A': ((k - 1) * a[0] + (n - k) * a[1]) / (n - 1) if k else None,
            'B': (k * b[0] + (n - k - 1) * b[1]) / (n - 1) if k < n else None}


def _birth(config, k):
    n = config['population']
    if k == 0:
        return 0.0, 1.0
    if k == n:
        return 1.0, 0.0
    fitness = payoffs(config, k)
    z = math.log(k) - math.log(n - k) + config['intensity'] * (fitness['A'] - fitness['B'])
    if z >= 0:
        e = math.exp(-z)
        return 1 / (1 + e), e / (1 + e)
    e = math.exp(z)
    return e / (1 + e), 1 / (1 + e)


def transition(config, count):
    """Probabilities of increasing, decreasing, or retaining A count."""
    cfg = _model(config)
    n = cfg['population']
    k = _integer(count, 0, n, 'count')
    a, b = _birth(cfg, k)
    mu = cfg['mutation']
    offspring_a = a * (1 - mu) + b * mu
    offspring_b = b * (1 - mu) + a * mu
    up = offspring_a * ((n - k) / n)
    down = offspring_b * (k / n)
    return {'increase': up, 'decrease': down, 'unchanged': max(0.0, 1 - up - down)}


def fixation_probability(config, count):
    """Exact probability of eventual A fixation in the mutation-free chain."""
    cfg = _model(config)
    n = cfg['population']
    k = _integer(count, 0, n, 'count')
    if cfg['mutation'] != 0:
        raise ValueError('fixation probability requires zero mutation')
    if k == 0:
        return 0.0
    if k == n:
        return 1.0
    # For exponential fitness the down/up transition ratio at i is
    # exp(-intensity * (payoff_A - payoff_B)); compute products in log space.
    logs = [0.0]
    for i in range(1, n):
        p = payoffs(cfg, i)
        logs.append(logs[-1] - cfg['intensity'] * (p['A'] - p['B']))
    maximum = max(logs)
    weights = [math.exp(x - maximum) for x in logs]
    return math.fsum(weights[:k]) / math.fsum(weights)


def stationary_distribution(config):
    """Stationary count distribution for positive symmetric mutation."""
    cfg = _model(config)
    n = cfg['population']
    if cfg['mutation'] == 0:
        raise ValueError('stationary distribution requires positive mutation')
    logs = [0.0]
    for k in range(n):
        up = transition(cfg, k)['increase']
        down = transition(cfg, k + 1)['decrease']
        if up == 0 or down == 0:
            raise ValueError('mutation is too small for floating point transition probabilities')
        logs.append(logs[-1] + math.log(up) - math.log(down))
    maximum = max(logs)
    weights = [math.exp(x - maximum) for x in logs]
    total = math.fsum(weights)
    return [w / total for w in weights]


def create_checkpoint(config, count, seed):
    cfg = _model(config)
    _integer(count, 0, cfg['population'], 'count')
    return wrap({'kind': 'well-mixed-moran', 'version': 1, 'model': cfg,
                 'seed': _seed(seed), 'origin_tick': 0, 'initial_count': count,
                 'tick': 0, 'count': count})


def inspect_checkpoint(checkpoint):
    payload = verify(checkpoint)
    fields = {'kind', 'version', 'model', 'seed', 'origin_tick', 'initial_count', 'tick', 'count'}
    if not isinstance(payload, dict) or set(payload) != fields or payload['kind'] != 'well-mixed-moran' or type(payload['version']) is not int or payload['version'] != 1:
        raise ValueError('invalid checkpoint')
    cfg = _model(payload['model'])
    if not isinstance(payload['seed'], str) or _seed(payload['seed']) != payload['seed']:
        raise ValueError('invalid seed')
    origin = _integer(payload['origin_tick'], 0, _U64, 'origin tick')
    tick = _integer(payload['tick'], origin, _U64, 'tick')
    initial = _integer(payload['initial_count'], 0, cfg['population'], 'initial count')
    count = _integer(payload['count'], 0, cfg['population'], 'count')
    if abs(count - initial) > tick - origin:
        raise ValueError('impossible count displacement')
    return copy.deepcopy(payload)


def _draw(seed, tick):
    digest = hashlib.sha256(b'abmseed-moran-v1\0' + struct.pack('>QQ', int(seed), tick)).digest()
    return (int.from_bytes(digest[:8], 'big') >> 11) / 2**53


def advance(checkpoint, steps):
    """Advance a checkpoint and return a new checkpoint and full trajectory."""
    payload = inspect_checkpoint(checkpoint)
    steps = _integer(steps, 0, _MAX_STEPS, 'steps')
    if payload['tick'] + steps > _U64:
        raise ValueError('tick overflow')
    cfg = payload['model']
    trace = [{'tick': payload['tick'], 'count': payload['count']}]
    for _ in range(steps):
        probabilities = transition(cfg, payload['count'])
        draw = _draw(payload['seed'], payload['tick'])
        if draw < probabilities['increase']:
            payload['count'] += 1
        elif draw < probabilities['increase'] + probabilities['decrease']:
            payload['count'] -= 1
        payload['tick'] += 1
        trace.append({'tick': payload['tick'], 'count': payload['count']})
    return {'checkpoint': wrap(payload), 'trajectory': trace}


def fork(checkpoint, config, *, seed=None):
    """Start a new branch at the current count and tick with a new model."""
    payload = inspect_checkpoint(checkpoint)
    new = _model(config)
    if new['population'] != payload['model']['population']:
        raise ValueError('population cannot change in a fork')
    payload['model'] = new
    payload['seed'] = payload['seed'] if seed is None else _seed(seed)
    payload['origin_tick'] = payload['tick']
    payload['initial_count'] = payload['count']
    return wrap(payload)


def ensemble(config, count, seeds, steps):
    """Run independent keyed seeds; report final counts and fixation outcomes."""
    cfg = _model(config)
    _integer(count, 0, cfg['population'], 'count')
    if not isinstance(seeds, list) or not 1 <= len(seeds) <= 1000:
        raise ValueError('expected 1 to 1000 seeds')
    seeds = [_seed(s) for s in seeds]
    if len(seeds) != len(set(seeds)):
        raise ValueError('duplicate seed')
    steps = _integer(steps, 0, _MAX_STEPS, 'steps')
    if len(seeds) * steps > _MAX_BATCH_STEPS:
        raise ValueError('ensemble exceeds step budget')
    results = []
    for seed in seeds:
        final = inspect_checkpoint(advance(create_checkpoint(cfg, count, seed), steps)['checkpoint'])
        results.append({'seed': seed, 'count': final['count']})
    counts = [r['count'] for r in results]
    return {'model': cfg, 'initial_count': count, 'steps': steps, 'results': results,
            'mean_count': math.fsum(counts) / len(counts),
            'at_zero': sum(k == 0 for k in counts),
            'at_population': sum(k == cfg['population'] for k in counts)}


def trajectory_csv(trajectory):
    """Export a trajectory; reject altered values and nonconsecutive ticks."""
    if not isinstance(trajectory, list) or not 1 <= len(trajectory) <= _MAX_STEPS + 1:
        raise ValueError('invalid trajectory')
    previous_tick = previous_count = None
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['tick', 'count'])
    for item in trajectory:
        if not isinstance(item, dict) or set(item) != {'tick', 'count'}:
            raise ValueError('invalid trajectory row')
        tick = _integer(item['tick'], 0, _U64, 'tick')
        count = _integer(item['count'], 0, 1000, 'count')
        if previous_tick is not None and (tick != previous_tick + 1 or abs(count - previous_count) > 1):
            raise ValueError('invalid trajectory sequence')
        writer.writerow([tick, count])
        previous_tick, previous_count = tick, count
    return stream.getvalue()
