"""Attach caller-supplied source provenance to a calibration bundle.

A revision is a full 40- or 64-digit Git object ID. The revision and dirty flag
are assertions by the caller and are not verified against the installed wheel.
A dirty flag requires preserving changes separately for future reproduction.
"""
import json
import sys
from .bundle import inspect
from .digest import load_json, wrap, verify


def attach(bundle, revision, dirty):
    inspect(bundle)
    if not isinstance(revision, str) or len(revision) not in (40, 64) or any(c not in '0123456789abcdefABCDEF' for c in revision):
        raise ValueError('revision must be a full hexadecimal Git object ID')
    if type(dirty) is not bool:
        raise ValueError('dirty must be a boolean')
    return wrap({'format_version':1, 'kind':'calibration-provenance', 'revision':revision.lower(), 'dirty':dirty, 'bundle':bundle})


def inspect_provenance(envelope):
    item = verify(envelope)
    if not isinstance(item, dict) or item.get('kind') != 'calibration-provenance' or item.get('format_version') != 1:
        raise ValueError('unsupported provenance format')
    expected = attach(item['bundle'], item['revision'], item['dirty'])
    if expected != envelope:
        raise ValueError('invalid provenance envelope')
    return item


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('attach','inspect'):
        raise SystemExit('usage: python -m tools.experiment.bundle_provenance attach|inspect')
    data = load_json(sys.stdin)
    result = attach(data['bundle'],data['revision'],data['dirty']) if sys.argv[1] == 'attach' else inspect_provenance(data)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
