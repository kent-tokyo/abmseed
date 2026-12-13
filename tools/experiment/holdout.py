"""Evaluate ranked parameters on model seeds absent from the training run.

Input JSON has `ranking`, `training`, and `seeds`. `training` is the full
output of evaluate_design. Holdout seeds must be distinct and disjoint from
the training seeds. This tests new simulation seeds, not empirical validity.
"""
import copy
import json
import sys
from .digest import load_json
from .validation import schelling_dimensions, schelling_parameters
import abmseed


def evaluate_holdout(ranking, training, seeds):
    if ranking['engine_version'] != training['engine_version'] or ranking['engine_version'] != abmseed.__version__:
        raise ValueError('engine version mismatch')
    schelling_dimensions(training['width'], training['height'], training['steps'])
    if not isinstance(seeds, list) or not seeds:
        raise ValueError('holdout seeds must be nonempty')
    parsed = []
    for raw in seeds:
        if isinstance(raw, bool) or not isinstance(raw, (int, str)):
            raise ValueError('seed must be an integer or decimal string')
        if isinstance(raw, str) and (not raw.isascii() or not raw.isdecimal()):
            raise ValueError('seed must be a decimal string')
        seed = int(raw)
        if not 0 <= seed < 2**64:
            raise ValueError('seed is outside the u64 range')
        parsed.append(seed)
    training_seeds = training['seeds']
    if not isinstance(training_seeds, list) or not training_seeds:
        raise ValueError('training seeds must be a nonempty array')
    for raw in training_seeds:
        if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
            raise ValueError('training seed must be canonical u64 text')
        seed = int(raw)
        if not 0 <= seed < 2**64 or str(seed) != raw:
            raise ValueError('training seed must be canonical u64 text')
    if len(set(parsed)) != len(parsed) or set(map(str, parsed)) & set(training_seeds):
        raise ValueError('holdout seeds must be distinct and disjoint from training')
    entries = training['candidates']
    ids = [c['index'] for c in entries]
    ranked_ids = [item['index'] for item in ranking['ranked']]
    if not ranked_ids or len(set(ids)) != len(ids) or len(set(ranked_ids)) != len(ranked_ids):
        raise ValueError('training and selected candidate indices must be unique and selection nonempty')
    if any(isinstance(i, bool) or not isinstance(i, int) or i < 0 for i in ids + ranked_ids):
        raise ValueError('candidate indices must be nonnegative integers')
    for candidate in entries:
        schelling_parameters(candidate['parameters'])
    candidates = {c['index']: c['parameters'] for c in entries}
    results = []
    for item in ranking['ranked']:
        params = item['parameters']
        schelling_parameters(params)
        if candidates.get(item['index']) != params:
            raise ValueError('ranked parameters do not match the training evaluation')
        rows = []
        for seed in parsed:
            model = abmseed.Schelling(training['width'], training['height'], params['density'], params['threshold'], seed)
            rows.append({'seed': str(seed), 'statistics': model.step(training['steps'])})
        results.append({'index': item['index'], 'parameters': copy.deepcopy(params), 'outcomes': rows})
    return {'format_version': 1, 'engine_version': abmseed.__version__, 'training_seeds': list(training['seeds']),
            'seeds': [str(s) for s in parsed], 'width': training['width'], 'height': training['height'],
            'steps': training['steps'], 'candidates': results}


def main():
    spec = load_json(sys.stdin)
    json.dump(evaluate_holdout(spec['ranking'], spec['training'], spec['seeds']), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
