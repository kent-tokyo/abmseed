"""Record an initial checkpoint and its threshold fork together.

The digest detects modifications but does not authenticate the origin. The
fork is recomputed when the record is inspected.
"""
import json
import sys
from .record_version import is_version_one
from .checkpoint_fork import fork
from .digest import load_json, verify, wrap


def create(original, threshold):
    branch=fork(original,threshold)
    return wrap({'format_version':1,'kind':'schelling-fork','original':original,
                 'threshold':threshold,'branch':branch})


def inspect(record):
    value=verify(record)
    if not isinstance(value,dict) or set(value) != {'format_version','kind','original','threshold','branch'}:
        raise ValueError('invalid fork record')
    if not is_version_one(value['format_version']) or value['kind']!='schelling-fork':
        raise ValueError('unsupported fork record')
    if create(value['original'],value['threshold']) != record:
        raise ValueError('fork does not match original')
    return value


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ('create','inspect'):
        raise SystemExit('usage: python -m tools.experiment.checkpoint_fork_record create|inspect')
    value=load_json(sys.stdin)
    result=create(value['checkpoint'],value['threshold']) if sys.argv[1]=='create' else inspect(value)
    json.dump(result,sys.stdout,indent=2,allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
