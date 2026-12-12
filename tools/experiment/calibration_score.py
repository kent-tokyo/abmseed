"""Score each candidate against an observed final neighbor share.

The score is mean absolute error over all specified model seeds. A candidate
with any undefined share has a null score and reports its valid/total counts.
This is one aggregate target, not validation against individual observations.
"""
import copy
import json
import math
import sys
from .digest import load_json


def score(evaluation, observed):
    if isinstance(observed, bool) or not isinstance(observed, (int, float)) or not math.isfinite(observed) or not 0 <= observed <= 1:
        raise ValueError('observed share must be finite and between 0 and 1')
    if type(evaluation['format_version']) is not int or evaluation['format_version'] != 1 or not isinstance(evaluation['seeds'], list) or not evaluation['seeds']:
        raise ValueError('invalid evaluation')
    for seed in evaluation['seeds']:
        if not isinstance(seed, str) or not seed.isascii() or not seed.isdecimal():
            raise ValueError('seed must be canonical u64 text')
        number = int(seed)
        if not 0 <= number < 2**64 or str(number) != seed:
            raise ValueError('seed must be canonical u64 text')
    candidates = evaluation['candidates']
    if not isinstance(candidates, list) or not candidates:
        raise ValueError('evaluation must contain candidates')
    ids = [item['index'] for item in candidates]
    if any(isinstance(i, bool) or not isinstance(i, int) or i < 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('candidate indices must be unique nonnegative integers')
    scored = []
    for candidate in candidates:
        outcomes = candidate['outcomes']
        if [o['seed'] for o in outcomes] != evaluation['seeds']:
            raise ValueError('candidate seed order does not match evaluation')
        errors = []
        for row in outcomes:
            value = row['statistics']['same_neighbor_share']
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError('neighbor share is invalid')
            errors.append(abs(value - observed))
        scored.append({'index': candidate['index'], 'parameters': copy.deepcopy(candidate['parameters']),
                       'mean_absolute_error': math.fsum(errors) / len(errors) if len(errors) == len(outcomes) else None,
                       'valid': len(errors), 'total': len(outcomes)})
    return copy.deepcopy({'format_version': 1, 'observed_share': observed, 'evaluation': evaluation, 'scores': scored})


def main():
    spec = load_json(sys.stdin)
    json.dump(score(spec['evaluation'], spec['observed_share']), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
