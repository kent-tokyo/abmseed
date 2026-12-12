"""Inspect a calibration bundle and recompute its simulation outcomes.

The digest and derived values are checked before simulation. Successful replay
confirms agreement with the currently installed engine for these inputs; it is
not a cryptographic identity check of the original binary or an empirical test.
"""
import json
import sys
from .bundle import inspect
from .digest import load_json
from .verify_evaluation import verify


def verify_bundle(envelope):
    payload = inspect(envelope)
    report = verify(payload['evaluation'])
    return {'format_version':1, 'digest':envelope['digest'], 'engine_version':report['engine_version'],
            'candidates':report['candidates'], 'outcomes':report['outcomes'], 'simulations':report['simulations']}


def main():
    json.dump(verify_bundle(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
