"""Bounded Python agent registry with replayable lifecycle records.

This is a small-model convenience layer. Native batch random draws are keyed by
seed, tick, agent ID and stream; the registry does not execute model callbacks.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import re
from typing import Any

from .abmseed import random_draws as _native_draws
from .abmseed import random_samples as _native_samples

_MAX_AGENTS = 1000
_MAX_EVENTS = 5000
_MAX_PAYLOAD_BYTES = 20_000_000
_U32 = 2**32 - 1
_U64 = 2**64 - 1
_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
_HEX = re.compile(r'^[0-9a-f]{64}$')


def _uint(value: Any, maximum: int, label: str) -> int:
    if type(value) is int:
        number = value
    elif isinstance(value, str) and re.fullmatch(r'0|[1-9][0-9]{0,19}', value):
        number = int(value)
    else:
        raise ValueError(f'invalid {label}')
    if not 0 <= number <= maximum:
        raise ValueError(f'invalid {label}')
    return number


def _name(value: Any) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise ValueError('invalid kind or decision label')
    return value


def _bytes(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (TypeError, ValueError, RecursionError, UnicodeError):
        raise ValueError('value must be valid JSON') from None


def _json(value: Any, max_bytes: int) -> Any:
    active: set[int] = set()
    nodes = 0
    def visit(item: Any, depth: int) -> Any:
        nonlocal nodes
        nodes += 1
        if nodes > 1024 or depth > 8:
            raise ValueError('JSON value exceeds structural limits')
        if item is None or type(item) is bool:
            return item
        if type(item) is int and -(2**63) <= item < 2**63:
            return item
        if type(item) is float and math.isfinite(item) and abs(item) <= 1e100:
            return item
        if type(item) is str and len(item) <= 512:
            return item
        if type(item) not in (list, dict) or len(item) > 128:
            raise ValueError('unsupported JSON value')
        identity = id(item)
        if identity in active:
            raise ValueError('cyclic JSON value')
        active.add(identity)
        try:
            if type(item) is list:
                return [visit(child, depth + 1) for child in item]
            if any(type(key) is not str or len(key) > 128 for key in item):
                raise ValueError('invalid JSON key')
            return {key: visit(child, depth + 1) for key, child in item.items()}
        finally:
            active.remove(identity)
    clean = visit(value, 0)
    if len(_bytes(clean)) > max_bytes:
        raise ValueError('JSON value exceeds byte limit')
    return clean


def _attributes(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError('attributes must be an object')
    return _json(value, 4096)


def _hash(value: Any) -> str:
    return hashlib.sha256(_bytes(value)).hexdigest()


def _pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError('non-finite JSON number')


class AgentRegistry:
    """Mutable registry with stable u32 IDs, u64 ticks and explicit events."""

    def __init__(self, seed: int | str = 0):
        self._seed = _uint(seed, _U64, 'seed')
        self._tick = 0
        self._next_id = 0
        self._agents: dict[int, dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []

    def _capacity(self, events: int, agents: int = 0) -> None:
        if len(self._events) + events > _MAX_EVENTS or len(self._agents) + agents > _MAX_AGENTS or self._next_id + agents > _U32 + 1:
            raise ValueError('registry resource limit exceeded')

    def _id(self, value: int | str) -> int:
        ident = _uint(value, _U32, 'agent ID')
        if ident not in self._agents:
            raise ValueError('agent does not exist')
        return ident

    def _log(self, ident: int, kind: str, action: str, detail: dict[str, Any]) -> None:
        self._events.append({'sequence': len(self._events), 'tick': str(self._tick), 'id': str(ident),
                             'kind': kind, 'action': action, 'detail': copy.deepcopy(detail)})

    def seed(self) -> int:
        return self._seed

    def tick(self) -> int:
        return self._tick

    def advance_tick(self, steps: int = 1) -> int:
        if type(steps) is not int or not 1 <= steps <= _U64 or self._tick + steps > _U64:
            raise ValueError('invalid tick increment')
        self._tick += steps
        return self._tick

    def add(self, kind: str, attributes: dict[str, Any]) -> int:
        return self.add_many([{'kind': kind, 'attributes': attributes}])[0]

    def add_many(self, records: list[dict[str, Any]]) -> list[int]:
        if not isinstance(records, list) or len(records) > _MAX_AGENTS:
            raise ValueError('invalid agent batch')
        clean = []
        for row in records:
            if not isinstance(row, dict) or set(row) != {'kind', 'attributes'}:
                raise ValueError('invalid agent record')
            clean.append((_name(row['kind']), _attributes(row['attributes'])))
        self._capacity(len(clean), len(clean))
        ids = []
        for kind, attributes in clean:
            ident = self._next_id
            self._next_id += 1
            self._agents[ident] = {'kind': kind, 'attributes': attributes}
            self._log(ident, kind, 'birth', {'hash': _hash(attributes)})
            ids.append(ident)
        return ids

    def remove(self, ident: int | str) -> None:
        self.remove_many([ident])

    def remove_many(self, identifiers: list[int | str]) -> None:
        if not isinstance(identifiers, list) or len(identifiers) > _MAX_AGENTS:
            raise ValueError('invalid ID batch')
        ids = [self._id(value) for value in identifiers]
        if len(set(ids)) != len(ids):
            raise ValueError('duplicate agent ID')
        self._capacity(len(ids))
        for ident in ids:
            record = self._agents.pop(ident)
            self._log(ident, record['kind'], 'remove', {'hash': _hash(record['attributes'])})

    def replace(self, ident: int | str, attributes: dict[str, Any]) -> None:
        agent = self._id(ident)
        clean = _attributes(attributes)
        self._capacity(1)
        self._agents[agent]['attributes'] = clean
        self._log(agent, self._agents[agent]['kind'], 'update', {'hash': _hash(clean)})

    def patch(self, ident: int | str, attributes: dict[str, Any]) -> None:
        self.patch_many([{'id': ident, 'attributes': attributes}])

    def patch_many(self, changes: list[dict[str, Any]]) -> None:
        if not isinstance(changes, list) or len(changes) > _MAX_AGENTS:
            raise ValueError('invalid update batch')
        prepared = []
        for row in changes:
            if not isinstance(row, dict) or set(row) != {'id', 'attributes'}:
                raise ValueError('invalid update record')
            ident = self._id(row['id'])
            patch = _attributes(row['attributes'])
            merged = _attributes({**self._agents[ident]['attributes'], **patch})
            prepared.append((ident, merged))
        if len({ident for ident, _ in prepared}) != len(prepared):
            raise ValueError('duplicate agent ID')
        self._capacity(len(prepared))
        for ident, merged in prepared:
            self._agents[ident]['attributes'] = merged
            self._log(ident, self._agents[ident]['kind'], 'update', {'hash': _hash(merged)})

    def unset(self, ident: int | str, keys: list[str]) -> None:
        agent = self._id(ident)
        if not isinstance(keys, list) or not keys or any(type(key) is not str for key in keys) or len(set(keys)) != len(keys):
            raise ValueError('invalid attribute keys')
        previous = self._agents[agent]['attributes']
        if any(key not in previous for key in keys):
            raise ValueError('attribute key not found')
        self.replace(agent, {key: value for key, value in previous.items() if key not in keys})

    def reclassify(self, ident: int | str, kind: str) -> None:
        agent, new_kind = self._id(ident), _name(kind)
        self._capacity(1)
        record = self._agents[agent]
        old_kind = record['kind']
        record['kind'] = new_kind
        self._log(agent, new_kind, 'reclassify', {'previous_kind': old_kind, 'hash': _hash(record['attributes'])})

    def get(self, ident: int | str) -> dict[str, Any]:
        agent = self._id(ident)
        return {'id': agent, **copy.deepcopy(self._agents[agent])}

    def exists(self, ident: int | str) -> bool:
        return _uint(ident, _U32, 'agent ID') in self._agents

    def ids(self) -> list[int]:
        return sorted(self._agents)

    def records(self) -> list[dict[str, Any]]:
        return [self.get(ident) for ident in self.ids()]

    def count(self) -> int:
        return len(self._agents)

    def count_by_kind(self) -> dict[str, int]:
        result: dict[str, int] = {}
        for ident in self.ids():
            kind = self._agents[ident]['kind']
            result[kind] = result.get(kind, 0) + 1
        return dict(sorted(result.items()))

    def by_kind(self, kind: str) -> list[dict[str, Any]]:
        kind = _name(kind)
        return [self.get(ident) for ident in self.ids() if self._agents[ident]['kind'] == kind]

    def filter_equal(self, key: str, value: Any) -> list[dict[str, Any]]:
        if type(key) is not str or len(key) > 128:
            raise ValueError('invalid attribute key')
        expected = _bytes(_json(value, 4096))
        return [self.get(ident) for ident in self.ids() if key in self._agents[ident]['attributes'] and _bytes(self._agents[ident]['attributes'][key]) == expected]

    def record_decision(self, ident: int | str, label: str, outcome: Any) -> None:
        agent, label = self._id(ident), _name(label)
        clean = _json(outcome, 2048)
        self._capacity(1)
        self._log(agent, self._agents[agent]['kind'], 'decision', {'label': label, 'outcome': clean})

    def events(self, *, action: str | None = None) -> list[dict[str, Any]]:
        if action is not None and action not in ('birth', 'remove', 'update', 'reclassify', 'decision'):
            raise ValueError('invalid event action')
        return copy.deepcopy([event for event in self._events if action is None or event['action'] == action])

    def decisions(self, ident: int | str | None = None) -> list[dict[str, Any]]:
        agent = None if ident is None else str(_uint(ident, _U32, 'agent ID'))
        return copy.deepcopy([event for event in self._events if event['action'] == 'decision' and (agent is None or event['id'] == agent)])

    def random_values(self, stream: int = 0) -> list[dict[str, int]]:
        stream = _uint(stream, _U32, 'stream')
        ids = self.ids()
        return [{'id': ident, 'value': value} for ident, value in zip(ids, _native_draws(self._seed, self._tick, ids, stream))]

    def random_samples(self, bound: int, stream: int = 0) -> list[dict[str, int]]:
        bound, stream = _uint(bound, _U32, 'bound'), _uint(stream, _U32, 'stream')
        if bound == 0:
            raise ValueError('bound must be positive')
        ids = self.ids()
        return [{'id': ident, 'value': value} for ident, value in zip(ids, _native_samples(self._seed, self._tick, ids, stream, bound))]

    def random_order(self, stream: int = 0) -> list[int]:
        return [row['id'] for row in sorted(self.random_values(stream), key=lambda row: (row['value'], row['id']))]

    def snapshot(self) -> dict[str, Any]:
        payload = {'kind': 'python-agent-registry', 'version': 1, 'seed': str(self._seed), 'tick': str(self._tick),
                   'next_id': str(self._next_id),
                   'agents': [{'id': str(ident), **copy.deepcopy(self._agents[ident])} for ident in self.ids()],
                   'events': self.events()}
        encoded = _bytes(payload)
        if len(encoded) > _MAX_PAYLOAD_BYTES:
            raise ValueError('snapshot exceeds byte limit')
        return {'format_version': 1, 'algorithm': 'sha256', 'digest': hashlib.sha256(encoded).hexdigest(), 'payload': payload}

    @classmethod
    def from_snapshot(cls, envelope: dict[str, Any]) -> AgentRegistry:
        if not isinstance(envelope, dict) or set(envelope) != {'format_version', 'algorithm', 'digest', 'payload'} or type(envelope['format_version']) is not int or envelope['format_version'] != 1 or envelope['algorithm'] != 'sha256' or not isinstance(envelope['digest'], str) or not _HEX.fullmatch(envelope['digest']):
            raise ValueError('invalid snapshot envelope')
        payload = envelope['payload']
        encoded = _bytes(payload)
        if len(encoded) > _MAX_PAYLOAD_BYTES or not hmac.compare_digest(envelope['digest'], hashlib.sha256(encoded).hexdigest()):
            raise ValueError('snapshot digest mismatch or byte limit exceeded')
        required = {'kind', 'version', 'seed', 'tick', 'next_id', 'agents', 'events'}
        if not isinstance(payload, dict) or set(payload) != required or payload['kind'] != 'python-agent-registry' or type(payload['version']) is not int or payload['version'] != 1:
            raise ValueError('invalid registry snapshot')
        for name, limit in [('seed', _U64), ('tick', _U64), ('next_id', _U32 + 1)]:
            if not isinstance(payload[name], str) or str(_uint(payload[name], limit, name)) != payload[name]:
                raise ValueError('noncanonical registry integer')
        if not isinstance(payload['agents'], list) or len(payload['agents']) > _MAX_AGENTS or not isinstance(payload['events'], list) or len(payload['events']) > _MAX_EVENTS:
            raise ValueError('snapshot exceeds resource limits')
        instance = cls(payload['seed'])
        instance._tick = int(payload['tick'])
        instance._next_id = int(payload['next_id'])
        last = -1
        for row in payload['agents']:
            if not isinstance(row, dict) or set(row) != {'id', 'kind', 'attributes'} or not isinstance(row['id'], str):
                raise ValueError('invalid snapshot agent')
            ident = _uint(row['id'], _U32, 'agent ID')
            if str(ident) != row['id'] or ident <= last or ident >= instance._next_id:
                raise ValueError('invalid agent ordering')
            instance._agents[ident] = {'kind': _name(row['kind']), 'attributes': _attributes(row['attributes'])}
            last = ident
        alive: dict[int, tuple[str, str]] = {}
        births = 0
        previous_tick = 0
        for index, event in enumerate(payload['events']):
            keys = {'sequence', 'tick', 'id', 'kind', 'action', 'detail'}
            if not isinstance(event, dict) or set(event) != keys or type(event['sequence']) is not int or event['sequence'] != index or not isinstance(event['tick'], str) or not isinstance(event['id'], str):
                raise ValueError('invalid event')
            tick = _uint(event['tick'], _U64, 'event tick')
            ident = _uint(event['id'], _U32, 'event ID')
            if str(tick) != event['tick'] or str(ident) != event['id'] or tick < previous_tick or tick > instance._tick:
                raise ValueError('invalid event ordering')
            previous_tick = tick
            kind, action, detail = _name(event['kind']), event['action'], event['detail']
            if not isinstance(detail, dict):
                raise ValueError('invalid event detail')
            if action == 'birth':
                if ident != births or set(detail) != {'hash'} or not isinstance(detail['hash'], str) or not _HEX.fullmatch(detail['hash']):
                    raise ValueError('invalid birth')
                alive[ident] = (kind, detail['hash']); births += 1
            elif action == 'update':
                if ident not in alive or alive[ident][0] != kind or set(detail) != {'hash'} or not isinstance(detail['hash'], str) or not _HEX.fullmatch(detail['hash']):
                    raise ValueError('invalid update')
                alive[ident] = (kind, detail['hash'])
            elif action == 'remove':
                if ident not in alive or set(detail) != {'hash'} or alive[ident] != (kind, detail['hash']):
                    raise ValueError('invalid removal')
                del alive[ident]
            elif action == 'reclassify':
                if ident not in alive or set(detail) != {'previous_kind', 'hash'} or alive[ident] != (detail['previous_kind'], detail['hash']):
                    raise ValueError('invalid reclassification')
                alive[ident] = (kind, detail['hash'])
            elif action == 'decision':
                if ident not in alive or alive[ident][0] != kind or set(detail) != {'label', 'outcome'}:
                    raise ValueError('invalid decision')
                _name(detail['label']); _json(detail['outcome'], 2048)
            else:
                raise ValueError('invalid event action')
        expected = {ident: (row['kind'], _hash(row['attributes'])) for ident, row in instance._agents.items()}
        if births != instance._next_id or alive != expected:
            raise ValueError('lifecycle events do not match agents')
        instance._events = copy.deepcopy(payload['events'])
        return instance

    def to_json(self) -> str:
        return _bytes(self.snapshot()).decode('utf-8')

    @classmethod
    def from_json(cls, text: str) -> AgentRegistry:
        if not isinstance(text, str) or len(text) > _MAX_PAYLOAD_BYTES:
            raise ValueError('invalid JSON input')
        value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_reject_constant)
        return cls.from_snapshot(value)

    def fork(self, *, seed: int | str | None = None) -> AgentRegistry:
        branch = self.from_snapshot(self.snapshot())
        if seed is not None:
            branch._seed = _uint(seed, _U64, 'seed')
        return branch


def first_divergence(left: AgentRegistry, right: AgentRegistry) -> dict[str, Any] | None:
    """First different event by sequence, not necessarily a causal divergence."""
    if not isinstance(left, AgentRegistry) or not isinstance(right, AgentRegistry):
        raise ValueError('expected two registries')
    a, b = left.events(), right.events()
    for index in range(max(len(a), len(b))):
        x = a[index] if index < len(a) else None
        y = b[index] if index < len(b) else None
        if _bytes(x) != _bytes(y):
            return {'index': index, 'left': x, 'right': y}
    return None


def compare_agents(left: AgentRegistry, right: AgentRegistry) -> dict[str, list[int]]:
    """Compare active IDs and values; callers must ensure shared identity."""
    if not isinstance(left, AgentRegistry) or not isinstance(right, AgentRegistry):
        raise ValueError('expected two registries')
    a, b = set(left.ids()), set(right.ids())
    return {'removed': sorted(a - b), 'added': sorted(b - a),
            'changed': [ident for ident in sorted(a & b) if _bytes(left.get(ident)) != _bytes(right.get(ident))]}
