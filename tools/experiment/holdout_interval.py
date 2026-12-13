"""Bootstrap a paired holdout difference in final neighbor share.

Input JSON contains `holdout`, `baseline_index`, `treatment_index`, `seed`,
`confidence`, and `resamples`. Pairs with an undefined share are omitted.
Seeds must be distinct canonical u64 strings. Percentile bounds use nearest
ranks. The interval describes simulation-seed
variation and does not account for selection or empirical measurement error.
"""
import json
import math
import platform
import random
import statistics
import sys
from .digest import load_json
from .validation import canonical_seeds, finite_number


def interval(holdout, baseline_index, treatment_index, seed, confidence, resamples):
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**64:
        raise ValueError('invalid bootstrap seed')
    if isinstance(resamples, bool) or not isinstance(resamples, int) or resamples <= 0:
        raise ValueError('resamples must be positive')
    if not finite_number(confidence) or not 0 < confidence < 1:
        raise ValueError('confidence must be strictly between zero and one')
    for index in (baseline_index, treatment_index):
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError('candidate indices must be nonnegative integers')
    canonical_seeds(holdout['seeds'], unique=True)
    candidates = holdout['candidates']
    def find(index):
        matches = [c for c in candidates if type(c['index']) is int and c['index'] == index]
        if len(matches) != 1: raise ValueError('candidate index must identify exactly one candidate')
        return matches[0]['outcomes']
    left, right = find(baseline_index), find(treatment_index)
    if [r['seed'] for r in left] != holdout['seeds'] or [r['seed'] for r in right] != holdout['seeds']:
        raise ValueError('holdout seed order differs')
    diffs = []
    for a, b in zip(left, right):
        x, y = a['statistics']['same_neighbor_share'], b['statistics']['same_neighbor_share']
        for v in (x, y):
            if v is not None and (not finite_number(v) or not 0 <= v <= 1):
                raise ValueError('invalid share')
        if x is not None and y is not None: diffs.append(y - x)
    if not diffs: raise ValueError('no defined paired observations')
    rng = random.Random(seed)
    estimates = sorted(statistics.fmean(rng.choice(diffs) for _ in diffs) for _ in range(resamples))
    tail = (1 - confidence) / 2
    def quantile(p):
        return estimates[min(len(estimates)-1, max(0, math.ceil(p * len(estimates))-1))]
    return {'format_version':1, 'baseline_index':baseline_index, 'treatment_index':treatment_index,
            'mean_difference':statistics.fmean(diffs), 'lower':quantile(tail), 'upper':quantile(1-tail),
            'valid':len(diffs), 'excluded':len(left)-len(diffs), 'confidence':confidence, 'resamples':resamples,
            'seed':str(seed), 'rng':'python-random-v1', 'python_implementation':platform.python_implementation(),
            'python_version':platform.python_version()}


def main():
    spec = load_json(sys.stdin)
    result = interval(*(spec[k] for k in ('holdout','baseline_index','treatment_index','seed','confidence','resamples')))
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
