"""Two-strategy evolutionary games on fixed rectangular lattices.

Site -1 is vacant; strategies A and B are 0 and 1. Fermi imitation and
mutation use site- and tick-keyed random draws independent of traversal order.
"""
import copy
import csv
import hashlib
import io
import math
import re
import struct

from .digest import canonical, verify, wrap

_U64 = 2**64 - 1
_MAX_CELLS = 10_000
_MAX_STEPS = 1_000
_MAX_WORK = 100_000
_MAX_EVENTS = 100_000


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


def model(width, height, payoff, *, neighborhood='von_neumann', periodic=False,
          payoff_mode='sum', update='synchronous', temperature=1, mutation=0):
    """Create a validated lattice and two-strategy payoff configuration."""
    width = _integer(width, 1, 100, 'width')
    height = _integer(height, 1, 100, 'height')
    if width * height > _MAX_CELLS:
        raise ValueError('too many cells')
    if not isinstance(payoff, (list, tuple)) or len(payoff) != 2 or any(not isinstance(row, (list, tuple)) or len(row) != 2 for row in payoff):
        raise ValueError('payoff must be a 2x2 matrix')
    matrix = [[_number(v, -1e6, 1e6, 'payoff') for v in row] for row in payoff]
    if neighborhood not in ('von_neumann', 'moore') or type(periodic) is not bool or payoff_mode not in ('sum', 'mean') or update not in ('synchronous', 'asynchronous'):
        raise ValueError('invalid lattice or update option')
    return {'width': width, 'height': height, 'payoff': matrix, 'neighborhood': neighborhood,
            'periodic': periodic, 'payoff_mode': payoff_mode, 'update': update,
            'temperature': _number(temperature, 1e-6, 1e6, 'temperature'),
            'mutation': _number(mutation, 0, 1, 'mutation')}


def _model(cfg):
    fields = {'width', 'height', 'payoff', 'neighborhood', 'periodic', 'payoff_mode', 'update', 'temperature', 'mutation'}
    if not isinstance(cfg, dict) or set(cfg) != fields:
        raise ValueError('invalid model')
    clean = model(cfg['width'], cfg['height'], cfg['payoff'], neighborhood=cfg['neighborhood'], periodic=cfg['periodic'], payoff_mode=cfg['payoff_mode'], update=cfg['update'], temperature=cfg['temperature'], mutation=cfg['mutation'])
    if canonical(clean) != canonical(cfg):
        raise ValueError('model must be canonical; use model()')
    return clean


def _board(cfg, board):
    if not isinstance(board, list) or len(board) != cfg['width'] * cfg['height'] or any(type(x) is not int or x not in (-1, 0, 1) for x in board):
        raise ValueError('board must contain one -1, 0 or 1 value per site')
    return board[:]


def _adjacency(cfg):
    w, h = cfg['width'], cfg['height']
    offsets = [(0, -1), (-1, 0), (1, 0), (0, 1)]
    if cfg['neighborhood'] == 'moore':
        offsets += [(-1, -1), (1, -1), (-1, 1), (1, 1)]
    result = []
    for index in range(w * h):
        x, y = index % w, index // w
        nearby = set()
        for dx, dy in offsets:
            nx, ny = x + dx, y + dy
            if cfg['periodic']:
                nx, ny = nx % w, ny % h
            if 0 <= nx < w and 0 <= ny < h:
                neighbor = ny * w + nx
                if neighbor != index:
                    nearby.add(neighbor)
        result.append(sorted(nearby))
    return result


def neighbors(cfg, site):
    cfg = _model(cfg)
    _integer(site, 0, cfg['width'] * cfg['height'] - 1, 'site')
    return _adjacency(cfg)[site]


def _payoff(cfg, board, adjacency, site):
    if board[site] == -1:
        return None
    values = [cfg['payoff'][board[site]][board[j]] for j in adjacency[site] if board[j] != -1]
    if not values:
        return 0.0
    total = math.fsum(values)
    return total if cfg['payoff_mode'] == 'sum' else total / len(values)


def payoffs(cfg, board):
    cfg = _model(cfg)
    board = _board(cfg, board)
    adjacency = _adjacency(cfg)
    return [_payoff(cfg, board, adjacency, i) for i in range(len(board))]


def imitation_probability(own, other, temperature):
    own = _number(own, -8e6, 8e6, 'own payoff')
    other = _number(other, -8e6, 8e6, 'neighbor payoff')
    temperature = _number(temperature, 1e-6, 1e6, 'temperature')
    z = (other - own) / temperature
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    exponent = math.exp(z)
    return exponent / (1 + exponent)


def create_checkpoint(cfg, board, seed):
    cfg = _model(cfg)
    return wrap({'kind': 'spatial-fermi', 'version': 1, 'model': cfg,
                 'board': _board(cfg, board), 'seed': _seed(seed), 'tick': 0})


def inspect_checkpoint(checkpoint):
    payload = verify(checkpoint)
    if not isinstance(payload, dict) or set(payload) != {'kind', 'version', 'model', 'board', 'seed', 'tick'} or payload['kind'] != 'spatial-fermi' or type(payload['version']) is not int or payload['version'] != 1:
        raise ValueError('invalid checkpoint')
    cfg = _model(payload['model'])
    _board(cfg, payload['board'])
    if not isinstance(payload['seed'], str) or _seed(payload['seed']) != payload['seed']:
        raise ValueError('invalid seed')
    _integer(payload['tick'], 0, _U64, 'tick')
    return copy.deepcopy(payload)


def _random(seed, tick, site, channel):
    source = b'abmseed-spatial-fermi-v1\0' + struct.pack('>QQIB', int(seed), tick, site, channel)
    return (int.from_bytes(hashlib.sha256(source).digest()[:8], 'big') >> 11) / 2**53


def _summary(cfg, board, adjacency, tick):
    scores = [_payoff(cfg, board, adjacency, i) for i in range(len(board))]
    a, b = board.count(0), board.count(1)
    edges = [(i, j) for i in range(len(board)) if board[i] != -1 for j in adjacency[i] if i < j and board[j] != -1]
    same = sum(board[i] == board[j] for i, j in edges)
    return {'tick': tick, 'strategy_a': a, 'strategy_b': b, 'vacant': board.count(-1),
            'fraction_a': a / (a + b) if a + b else None,
            'mean_payoff_a': math.fsum(scores[i] for i, x in enumerate(board) if x == 0) / a if a else None,
            'mean_payoff_b': math.fsum(scores[i] for i, x in enumerate(board) if x == 1) / b if b else None,
            'occupied_edges': len(edges), 'same_strategy_edges': same,
            'same_strategy_fraction': same / len(edges) if edges else None}


def summary(checkpoint):
    data = inspect_checkpoint(checkpoint)
    return _summary(data['model'], data['board'], _adjacency(data['model']), data['tick'])


def advance(checkpoint, steps, *, events=False):
    """Advance lattice and return checkpoint, per-step summaries and events."""
    data = inspect_checkpoint(checkpoint)
    steps = _integer(steps, 0, _MAX_STEPS, 'steps')
    if type(events) is not bool:
        raise ValueError('events must be boolean')
    if data['tick'] + steps > _U64 or len(data['board']) * steps > _MAX_WORK:
        raise ValueError('step budget or tick limit exceeded')
    if events and (len(data['board']) - data['board'].count(-1)) * steps > _MAX_EVENTS:
        raise ValueError('event budget exceeded')
    cfg, board, seed = data['model'], data['board'], data['seed']
    adjacency = _adjacency(cfg)
    series = [_summary(cfg, board, adjacency, data['tick'])]
    log = []
    for _ in range(steps):
        tick = data['tick']
        sites = [i for i, value in enumerate(board) if value != -1]
        if cfg['update'] == 'asynchronous':
            sites.sort(key=lambda i: (_random(seed, tick, i, 0), i))
        next_board = board[:] if cfg['update'] == 'synchronous' else board
        for i in sites:
            source = board
            old = source[i]
            eligible = [j for j in adjacency[i] if source[j] != -1]
            neighbor = None
            own_payoff = _payoff(cfg, source, adjacency, i)
            other_payoff = probability = None
            adopted = False
            result = old
            if eligible:
                neighbor = eligible[int(_random(seed, tick, i, 1) * len(eligible))]
                other_payoff = _payoff(cfg, source, adjacency, neighbor)
                probability = imitation_probability(own_payoff, other_payoff, cfg['temperature'])
                adopted = _random(seed, tick, i, 2) < probability
                if adopted:
                    result = source[neighbor]
            mutated = _random(seed, tick, i, 3) < cfg['mutation']
            if mutated:
                result = 1 - result
            next_board[i] = result
            if events:
                log.append({'tick': tick, 'site': i, 'previous': old, 'neighbor': neighbor,
                            'own_payoff': own_payoff, 'neighbor_payoff': other_payoff,
                            'imitation_probability': probability, 'adopted': adopted,
                            'mutated': mutated, 'result': result})
        board = next_board
        data['tick'] += 1
        series.append(_summary(cfg, board, adjacency, data['tick']))
    data['board'] = board
    return {'checkpoint': wrap(data), 'series': series, 'events': log if events else None}


def fork(checkpoint, cfg, *, seed=None):
    data = inspect_checkpoint(checkpoint)
    cfg = _model(cfg)
    if (cfg['width'], cfg['height']) != (data['model']['width'], data['model']['height']):
        raise ValueError('fork dimensions must match')
    data['model'] = cfg
    data['seed'] = data['seed'] if seed is None else _seed(seed)
    return wrap(data)


def board_csv(checkpoint):
    data = inspect_checkpoint(checkpoint)
    width = data['model']['width']
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['x', 'y', 'strategy'])
    for i, value in enumerate(data['board']):
        writer.writerow([i % width, i // width, value])
    return stream.getvalue()


def series_csv(series):
    fields = ['tick', 'strategy_a', 'strategy_b', 'vacant', 'fraction_a', 'mean_payoff_a', 'mean_payoff_b', 'occupied_edges', 'same_strategy_edges', 'same_strategy_fraction']
    if not isinstance(series, list) or not 1 <= len(series) <= _MAX_STEPS + 1:
        raise ValueError('invalid series')
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    for row in series:
        if not isinstance(row, dict) or set(row) != set(fields):
            raise ValueError('invalid series row')
        for value in row.values():
            if value is not None:
                try:
                    valid = type(value) in (int, float) and math.isfinite(value)
                except OverflowError:
                    valid = False
                if not valid:
                    raise ValueError('invalid numeric series value')
        writer.writerow(row)
    return stream.getvalue()
