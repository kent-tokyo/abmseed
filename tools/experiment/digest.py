"""Create and verify SHA-256 envelopes for JSON research artifacts.

The digest identifies the canonical JSON payload and detects accidental changes.
It is not a signature, so an attacker can replace both payload and digest.
"""
import hashlib
import hmac
import json
import sys


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def wrap(value):
    return {'format_version':1, 'algorithm':'sha256', 'digest':hashlib.sha256(canonical(value)).hexdigest(), 'payload':value}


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


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('wrap','verify'):
        raise SystemExit('usage: python -m tools.experiment.digest wrap|verify')
    value = json.load(sys.stdin)
    result = wrap(value) if sys.argv[1] == 'wrap' else verify(value)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
