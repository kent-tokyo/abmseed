"""Replayable, branchable sessions for the native market model.

A session stores actions and results, not native memory. Every operation replays
its entire history; this favors verification and portability over speed.
"""
import copy
import csv
import io
import json
import os
import sys
import tempfile

import abmseed
from .digest import canonical, load_json, verify, wrap
from .market_experiment import _integer, _u64


def _state(market):
    state = market.run_events(0)
    return {key: str(state[key]) for key in ('time', 'stock', 'supplied', 'sold', 'missed', 'processed')}


def _initial(spec):
    if type(spec) is not dict or set(spec) != {'buyers', 'initial_stock', 'seed'}:
        raise ValueError('invalid initial market fields')
    return {'buyers': _integer(spec['buyers'], 1_000_000, 'buyers'),
            'initial_stock': _integer(spec['initial_stock'], 2**32 - 1, 'initial stock'),
            'seed': _u64(spec['seed'], 'seed')}


def _apply(market, request):
    if type(request) is not dict or 'type' not in request:
        raise ValueError('invalid market action')
    kind = request['type']
    if kind == 'restock' and set(request) == {'type', 'time', 'quantity'}:
        time = _u64(request['time'], 'time')
        quantity = _integer(request['quantity'], 2**32 - 1, 'quantity')
        market.restock(int(time), quantity)
        return {'type': kind, 'time': time, 'quantity': quantity}
    if kind == 'leave' and set(request) == {'type', 'buyer'}:
        buyer = _integer(request['buyer'], 2**32 - 1, 'buyer')
        return {'type': kind, 'buyer': buyer, 'cancelled': market.leave(buyer)}
    if kind == 'advance' and set(request) == {'type', 'limit'}:
        limit = _integer(request['limit'], 2**32 - 1, 'limit')
        rows = []
        reason = 'limit'
        for _ in range(limit):
            before = _state(market)
            event = market.next_event()
            if event is None:
                reason = 'exhausted'
                break
            after = _state(market)
            detail = event['event']
            if set(detail) == {'Restock'}:
                event_type, buyer, quantity, outcome = 'restock', None, detail['Restock'], None
            elif set(detail) == {'Buy'}:
                event_type, buyer, quantity = 'buy', detail['Buy'], None
                outcome = 'sold' if int(after['sold']) > int(before['sold']) else 'missed'
            else:
                raise ValueError('unknown native market event')
            rows.append({'sequence': after['processed'], 'time': _u64(event['time'], 'event time'),
                         'type': event_type, 'buyer': buyer, 'quantity': quantity,
                         'outcome': outcome, 'stock_after': after['stock']})
        return {'type': kind, 'limit': limit, 'events': rows, 'stop_reason': reason}
    raise ValueError('invalid market action fields')


def create(buyers, initial_stock, seed):
    initial = _initial({'buyers': buyers, 'initial_stock': initial_stock, 'seed': seed})
    market = abmseed.Market(initial['buyers'], initial['initial_stock'], int(initial['seed']))
    return wrap({'format_version': 1, 'kind': 'market-session', 'engine_version': abmseed.__version__,
                 'initial': initial, 'actions': [], 'final': _state(market)})


def _replay(record):
    value = verify(record)
    if type(value) is not dict or set(value) != {'format_version', 'kind', 'engine_version', 'initial', 'actions', 'final'}:
        raise ValueError('invalid session fields')
    if type(value['format_version']) is not int or value['format_version'] != 1 or value['kind'] != 'market-session':
        raise ValueError('unsupported session format')
    if value['engine_version'] != abmseed.__version__:
        raise ValueError('session engine version does not match installed abmseed')
    initial = _initial(value['initial'])
    if initial != value['initial'] or type(value['actions']) is not list:
        raise ValueError('noncanonical session')
    market = abmseed.Market(initial['buyers'], initial['initial_stock'], int(initial['seed']))
    for action in value['actions']:
        if type(action) is not dict:
            raise ValueError('invalid action')
        kind = action.get('type')
        fields = {'restock': ('time', 'quantity'), 'leave': ('buyer',), 'advance': ('limit',)}.get(kind)
        if fields is None or any(field not in action for field in fields):
            raise ValueError('invalid action')
        request = {'type': kind, **{field: action[field] for field in fields}}
        if canonical(_apply(market, request)) != canonical(action):
            raise ValueError('market action does not replay')
    if canonical(_state(market)) != canonical(value['final']):
        raise ValueError('market final state does not replay')
    return market, copy.deepcopy(value)


def inspect(record):
    return _replay(record)[1]


def append(record, request):
    market, value = _replay(record)
    value['actions'].append(_apply(market, request))
    value['final'] = _state(market)
    return wrap(value)


def restock(record, time, quantity):
    return append(record, {'type': 'restock', 'time': time, 'quantity': quantity})


def leave(record, buyer):
    return append(record, {'type': 'leave', 'buyer': buyer})


def advance(record, limit):
    return append(record, {'type': 'advance', 'limit': limit})


def next_event(record):
    return advance(record, 1)


def actions(record):
    return inspect(record)['actions']


def events(record):
    return [copy.deepcopy(row) for action in actions(record) if action['type'] == 'advance' for row in action['events']]


def select(record, *, event_type=None, outcome=None, buyer=None):
    if event_type not in (None, 'buy', 'restock') or outcome not in (None, 'sold', 'missed'):
        raise ValueError('invalid event filter')
    if buyer is not None:
        _integer(buyer, 2**32 - 1, 'buyer')
    return [row for row in events(record) if (event_type is None or row['type'] == event_type)
            and (outcome is None or row['outcome'] == outcome) and (buyer is None or row['buyer'] == buyer)]


def timeline(record):
    value = inspect(record)
    stock = value['initial']['initial_stock']
    supplied = sold = missed = 0
    result = []
    for action in value['actions']:
        for row in action.get('events', []):
            if row['type'] == 'restock':
                supplied += row['quantity']
                stock += row['quantity']
            elif row['outcome'] == 'sold':
                sold += 1
                stock -= 1
            else:
                missed += 1
            result.append({'sequence': row['sequence'], 'time': row['time'], 'stock': str(stock),
                           'supplied': str(supplied), 'sold': str(sold), 'missed': str(missed)})
    return result


def series(record, metric):
    if metric not in ('stock', 'supplied', 'sold', 'missed'):
        raise ValueError('unknown timeline metric')
    return [{'sequence': row['sequence'], 'time': row['time'], 'value': row[metric]} for row in timeline(record)]


def gaps(record):
    previous = 0
    result = []
    for row in events(record):
        time = int(row['time'])
        result.append({'sequence': row['sequence'], 'time': row['time'], 'gap': str(time - previous)})
        previous = time
    return result


def summary(record):
    value = inspect(record)
    final = value['final']
    sold, missed = int(final['sold']), int(final['missed'])
    return {'initial': value['initial'], 'final': final, 'actions': len(value['actions']),
            'purchase_attempts': str(sold + missed), 'fulfillment_rate': sold / (sold + missed) if sold + missed else None}


def compare(left, right):
    a, b = inspect(left), inspect(right)
    if a['initial'] != b['initial'] or a['engine_version'] != b['engine_version']:
        raise ValueError('sessions must have the same initial market and engine')
    common = 0
    for x, y in zip(a['actions'], b['actions']):
        if canonical(x) != canonical(y):
            break
        common += 1
    return {'common_actions': common, 'left': a['final'], 'right': b['final'],
            'right_minus_left': {key: str(int(b['final'][key]) - int(a['final'][key])) for key in a['final']}}


def events_csv(record):
    output = io.StringIO(newline='')
    fields = ('sequence', 'time', 'type', 'buyer', 'quantity', 'outcome', 'stock_after')
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(events(record))
    return output.getvalue()


def save(path, record, overwrite=False):
    if type(overwrite) is not bool:
        raise ValueError('overwrite must be boolean')
    inspect(record)
    directory = os.path.dirname(os.path.abspath(path))
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=directory, prefix='.market-session-', delete=False) as stream:
            name = stream.name
            stream.write(canonical(record) + b'\n')
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(name, path)
            name = None
        else:
            os.link(name, path)
    finally:
        if name is not None:
            os.unlink(name)


def load(path):
    with open(path, encoding='utf-8') as stream:
        record = load_json(stream)
    inspect(record)
    return record


def resume_file(path, limit):
    record = advance(load(path), limit)
    save(path, record, overwrite=True)
    return record


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: python -m tools.experiment.market_session OPERATION < request.json')
    request = load_json(sys.stdin)
    op = sys.argv[1]
    operations = {
        'create': lambda: create(**request), 'inspect': lambda: inspect(request),
        'restock': lambda: restock(**request), 'leave': lambda: leave(**request),
        'advance': lambda: advance(**request), 'next': lambda: next_event(request),
        'actions': lambda: actions(request), 'events': lambda: events(request),
        'buys': lambda: select(request, event_type='buy'),
        'restocks': lambda: select(request, event_type='restock'),
        'sold': lambda: select(request, outcome='sold'), 'missed': lambda: select(request, outcome='missed'),
        'buyer': lambda: select(request['record'], buyer=request['buyer']),
        'timeline': lambda: timeline(request), 'stock': lambda: series(request, 'stock'),
        'supply': lambda: series(request, 'supplied'), 'sales': lambda: series(request, 'sold'),
        'missed-series': lambda: series(request, 'missed'), 'gaps': lambda: gaps(request),
        'summary': lambda: summary(request), 'compare': lambda: compare(**request),
        'events-csv': lambda: events_csv(request), 'save': lambda: save(**request),
        'load': lambda: load(request['path']), 'resume-file': lambda: resume_file(**request),
    }
    if op not in operations:
        raise SystemExit('unknown operation')
    result = operations[op]()
    if op == 'events-csv':
        sys.stdout.write(result)
    else:
        json.dump(result, sys.stdout, ensure_ascii=False, allow_nan=False)
        sys.stdout.write('\n')


if __name__ == '__main__':
    main()
