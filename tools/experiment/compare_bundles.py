"""Compare one candidate from each bundle using matched simulation seeds.

Bundles must describe the same engine, grid, steps, and ordered seed list.
The paired bootstrap interval quantifies variation over these simulation seeds,
not error in the observations or uncertainty from selecting candidates.
"""
import copy
import json
import sys
from .bundle import inspect
from .holdout_interval import interval
from .digest import load_json


def compare(left, right, left_index, right_index, seed, confidence, resamples):
    for index in (left_index, right_index):
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError('candidate indices must be nonnegative integers')
    a, b = inspect(left)['evaluation'], inspect(right)['evaluation']
    for field in ('engine_version','width','height','steps','seeds'):
        if a[field] != b[field]:
            raise ValueError(f'evaluations differ in {field}')
    def select(evaluation, index):
        rows = [c for c in evaluation['candidates'] if c['index'] == index]
        if len(rows) != 1: raise ValueError('candidate index must be unique')
        return rows[0]
    ca, cb = select(a,left_index), select(b,right_index)
    # Local IDs prevent collisions when both source indices are the same.
    left_row = dict(ca, index=0)
    right_row = dict(cb, index=1)
    result = interval({'seeds':a['seeds'],'candidates':[left_row,right_row]}, 0, 1, seed, confidence, resamples)
    result['baseline_index'], result['treatment_index'] = left_index, right_index
    return {'format_version':1, 'baseline_digest':left['digest'], 'treatment_digest':right['digest'],
            'baseline_index':left_index, 'treatment_index':right_index,
            'baseline_parameters':copy.deepcopy(ca['parameters']), 'treatment_parameters':copy.deepcopy(cb['parameters']), 'interval':result}


def main():
    spec = load_json(sys.stdin)
    result = compare(*(spec[k] for k in ('baseline','treatment','baseline_index','treatment_index','seed','confidence','resamples')))
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
