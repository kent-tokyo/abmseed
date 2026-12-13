"""Record and recompute a checkpoint fork's first divergence and final states.

Replay checks agreement with the installed engine. Digests detect accidental
changes and do not authenticate the original author or binary.
"""
import json
import sys
from .record_version import is_version_one
from .checkpoint_divergence import find
from .checkpoint_fork_record import inspect
from .digest import canonical, load_json, verify, wrap


def create(fork_record,steps):
    fork=inspect(fork_record)
    result=find(fork['original'],fork['branch'],steps)
    return wrap({'format_version':1,'kind':'schelling-fork-replay','fork_record':fork_record,
                 'steps':steps,'result':result})


def check(record):
    value=verify(record)
    if not isinstance(value,dict) or set(value)!={'format_version','kind','fork_record','steps','result'}:
        raise ValueError('invalid replay record')
    if not is_version_one(value['format_version']) or value['kind']!='schelling-fork-replay':
        raise ValueError('unsupported replay record')
    expected=create(value['fork_record'],value['steps'])
    # Version 1 records created before decimal tick metadata remain valid.
    fields = ('first_decision_tick_decimal', 'first_movement_tick_decimal')
    if all(field not in value['result'] for field in fields):
        for field in fields:
            expected['payload']['result'].pop(field)
        expected = wrap(expected['payload'])
    if canonical(expected)!=canonical(record): raise ValueError('replay result differs')
    return value


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ('create','check'):
        raise SystemExit('usage: python -m tools.experiment.checkpoint_fork_replay create|check')
    data=load_json(sys.stdin)
    result=create(data['fork_record'],data['steps']) if sys.argv[1]=='create' else check(data)
    json.dump(result,sys.stdout,indent=2,allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
