"""Evaluate a Latin hypercube design for Schelling density and threshold.

Read a design and an explicit list of model seeds from stdin as a JSON object
with keys `design`, `seeds`, `width`, `height`, and `steps`. Values for the
integer parameters are rounded down. Each candidate uses the same model seeds,
which permits paired comparisons. Undefined neighbor shares remain null.
"""
import copy
import json
import math
import sys
from .digest import load_json
import abmseed
from .validate_design import validate_design
from .validation import schelling_dimensions


def evaluate(spec):
    schelling_dimensions(spec['width'], spec['height'], spec['steps'])
    design = spec['design']
    validate_design(design)
    names = [axis['name'] for axis in design['dimensions']]
    if sorted(names) != ['density', 'threshold']:
        raise ValueError('design must contain density and threshold exactly once')
    seeds = spec['seeds']
    if not isinstance(seeds, list) or not seeds:
        raise ValueError('seeds must be a nonempty array')
    seed_values = []
    for seed in seeds:
        if isinstance(seed, bool) or not isinstance(seed, (int, str)):
            raise ValueError('seed must be an integer or decimal string')
        if isinstance(seed, str) and (not seed.isascii() or not seed.isdecimal()):
            raise ValueError('seed must be a decimal string')
        value = int(seed)
        if not 0 <= value < 2**64:
            raise ValueError('seed is outside the u64 range')
        seed_values.append(value)
    points = design['points']
    if not isinstance(points, list) or not points:
        raise ValueError('design must have at least one point')
    parameters = []
    for index, point in enumerate(points):
        if set(point) != set(names):
            raise ValueError(f'point {index} has unexpected parameters')
        values = [point[n] for n in ('density', 'threshold')]
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not 0 <= x < 101 for x in values):
            raise ValueError(f'point {index} is outside the model range')
        parameters.append(tuple(map(math.floor, values)))
    candidates = []
    cache = {}
    for index, (point, (density, threshold)) in enumerate(zip(points, parameters)):
        outcomes = []
        for seed in seed_values:
            key = (density, threshold, seed)
            if key not in cache:
                model = abmseed.Schelling(spec['width'], spec['height'], density, threshold, seed)
                cache[key] = model.step(spec['steps'])
            outcomes.append({'seed': str(seed), 'statistics': copy.deepcopy(cache[key])})
        candidates.append({'index': index, 'point': copy.deepcopy(point), 'parameters': {'density': density, 'threshold': threshold}, 'outcomes': outcomes})
    return {'format_version': 1, 'engine_version': abmseed.__version__, 'design': copy.deepcopy(design),
            'width': spec['width'], 'height': spec['height'], 'steps': spec['steps'],
            'seeds': [str(s) for s in seed_values], 'candidates': candidates}


def main():
    json.dump(evaluate(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
