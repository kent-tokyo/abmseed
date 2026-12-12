"""Create and verify SHA-256 envelopes for JSON research artifacts.

The digest identifies the canonical JSON payload and detects accidental changes.
It is not a signature, so an attacker can replace both payload and digest.
"""
import copy
import hashlib
import hmac
import json
import math
import sys


def _validate_json(value, active):
    if value is None or type(value) in (bool, int, float, str):
        return
    if type(value) not in (list, dict):
        raise ValueError('payload must contain only JSON values')
    identity = id(value)
    if identity in active:
        raise ValueError('circular JSON value')
    active.add(identity)
    try:
        if isinstance(value, dict):
            if any(type(key) is not str for key in value):
                raise ValueError('JSON object keys must be strings')
            items = value.values()
        else:
            items = value
        for item in items:
            _validate_json(item, active)
    finally:
        active.remove(identity)


def canonical(value):
    _validate_json(value, set())
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def wrap(value):
    data = canonical(value)
    return {'format_version':1, 'algorithm':'sha256', 'digest':hashlib.sha256(data).hexdigest(), 'payload':copy.deepcopy(value)}


def verify(envelope):
    if not isinstance(envelope, dict) or set(envelope) != {'format_version','algorithm','digest','payload'}:
        raise ValueError('invalid digest envelope')
    expected = envelope['digest']
    if type(envelope['format_version']) is not int or envelope['format_version'] != 1 or envelope['algorithm'] != 'sha256':
        raise ValueError('unsupported digest envelope')
    if not isinstance(expected, str) or len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected):
        raise ValueError('invalid SHA-256 digest')
    actual = hashlib.sha256(canonical(envelope['payload'])).hexdigest()
    if not hmac.compare_digest(expected, actual):
        raise ValueError('payload digest mismatch')
    return envelope['payload']


def load_json(stream):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f'duplicate JSON key: {key}')
            result[key] = value
        return result
    def constant(value):
        raise ValueError(f'non-finite JSON number: {value}')
    def finite_float(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError(f'non-finite JSON number: {text}')
        return value
    return json.load(stream, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite_float)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('wrap','verify'):
        raise SystemExit('usage: python -m tools.experiment.digest wrap|verify')
    value = load_json(sys.stdin)
    result = wrap(value) if sys.argv[1] == 'wrap' else verify(value)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
