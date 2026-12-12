"""Summarize Spearman rank correlations between parameters and errors.

Ties receive average ranks. Undefined scores are excluded. A constant column
or fewer than two valid candidates yields a null correlation. These marginal
correlations are exploratory and cannot quantify parameter interactions.
"""
import json
import math
import statistics
import sys
from .digest import load_json


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        rank = (i + 1 + j) / 2.0
        for k in range(i, j): result[order[k]] = rank
        i = j
    return result


def summarize(scored):
    valid = []
    for item in scored['scores']:
        value = item['mean_absolute_error']
        if value is None: continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError('invalid score')
        valid.append(item)
    result = {}
    for name in ('density', 'threshold'):
        params = [item['parameters'][name] for item in valid]
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in params):
            raise ValueError('invalid parameter')
        errors = [item['mean_absolute_error'] for item in valid]
        if len(valid) < 2 or len(set(params)) < 2 or len(set(errors)) < 2:
            result[name] = None
        else:
            result[name] = statistics.correlation(ranks(params), ranks(errors))
    return {'format_version': 1, 'method': 'spearman-average-rank', 'valid': len(valid),
            'excluded': len(scored['scores']) - len(valid), 'correlations': result}


def main():
    json.dump(summarize(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
