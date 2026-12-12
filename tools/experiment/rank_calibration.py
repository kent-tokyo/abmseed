"""Rank scored candidates by mean absolute error, preserving order on ties.

Null scores are excluded and reported. Ranked candidates retain their integer
model parameters and design indices. Ranking is exploratory and does not
measure uncertainty or demonstrate out-of-sample fit.
"""
import argparse
import copy
import json
import math
import sys
from .digest import load_json


def rank(scored, limit):
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError('limit must be a positive integer')
    values = scored['scores']
    indices = [row['index'] for row in values]
    if any(isinstance(i, bool) or not isinstance(i, int) or i < 0 for i in indices) or len(set(indices)) != len(indices):
        raise ValueError('score indices must be unique nonnegative integers')
    eligible = []
    for row in values:
        val = row['mean_absolute_error']
        if val is None:
            continue
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
            raise ValueError('invalid score')
        eligible.append(row)
    eligible.sort(key=lambda row: row['mean_absolute_error'])
    return {'format_version': 1, 'observed_share': scored['observed_share'],
            'engine_version': scored['evaluation']['engine_version'],
            'excluded': len(values) - len(eligible), 'ranked': [copy.deepcopy(row) for row in eligible[:limit]]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=10)
    args = parser.parse_args(argv)
    json.dump(rank(load_json(sys.stdin), args.limit), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
