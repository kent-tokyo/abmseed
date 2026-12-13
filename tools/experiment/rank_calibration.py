"""Rank scored candidates by mean absolute error, preserving order on ties.

Null scores are excluded and reported. Ranked candidates retain their integer
model parameters and design indices. Ranking is exploratory and does not
measure uncertainty or demonstrate out-of-sample fit.
"""
import argparse
import copy
import json
import sys
from .digest import load_json
from .validation import finite_number


def rank(scored, limit):
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError('limit must be a positive integer')
    if not finite_number(scored['observed_share']) or not 0 <= scored['observed_share'] <= 1:
        raise ValueError('observed share must be between zero and one')
    values = scored['scores']
    indices = [row['index'] for row in values]
    if any(isinstance(i, bool) or not isinstance(i, int) or i < 0 for i in indices) or len(set(indices)) != len(indices):
        raise ValueError('score indices must be unique nonnegative integers')
    eligible = []
    for row in values:
        val = row['mean_absolute_error']
        if 'valid' in row or 'total' in row:
            valid, total = row.get('valid'), row.get('total')
            if type(valid) is not int or type(total) is not int or total <= 0 or not 0 <= valid <= total:
                raise ValueError('invalid outcome counts')
            if (val is None) != (valid < total):
                raise ValueError('score does not match outcome completeness')
        if val is None:
            continue
        if not finite_number(val) or not 0 <= val <= 1:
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
