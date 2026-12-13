"""Recompute each calibration outcome and verify recorded statistics.

Input is an evaluation or holdout JSON object. The installed engine version
must match the recorded version. This verifies the listed conditions and
outputs on the current installation, not the original source provenance.
"""
import json
import math
import sys
from .digest import load_json
from .validate_design import validate_design
from .validation import schelling_dimensions, schelling_parameters
import abmseed


def verify(evaluation):
    if type(evaluation['format_version']) is not int or evaluation['format_version'] != 1 or evaluation['engine_version'] != abmseed.__version__:
        raise ValueError('incompatible evaluation version')
    schelling_dimensions(evaluation['width'], evaluation['height'], evaluation['steps'])
    seeds = evaluation['seeds']
    if not isinstance(seeds, list) or not seeds:
        raise ValueError('evaluation has no seeds')
    identifiers = [candidate['index'] for candidate in evaluation['candidates']]
    if any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in identifiers) or len(set(identifiers)) != len(identifiers):
        raise ValueError('invalid or duplicate candidate index')
    has_design = 'design' in evaluation
    design = evaluation.get('design')
    if has_design:
        bounds = validate_design(design)
        if set(bounds) != {'density', 'threshold'}:
            raise ValueError('design parameters differ from model')
        if len(evaluation['candidates']) != len(design['points']):
            raise ValueError('candidate count differs from design')
    seen, cache = set(), {}
    checked = 0
    for candidate in evaluation['candidates']:
        index = candidate['index']
        if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index in seen:
            raise ValueError('invalid or duplicate candidate index')
        seen.add(index)
        params = candidate['parameters']
        schelling_parameters(params)
        if has_design:
            if index >= len(design['points']):
                raise ValueError('candidate index is outside design')
            point = design['points'][index]
            if json.dumps(candidate['point'], sort_keys=True, allow_nan=False) != json.dumps(point, sort_keys=True, allow_nan=False):
                raise ValueError('candidate point differs from design')
            expected_params = {name: math.floor(point[name]) for name in ('density', 'threshold')}
            if set(params) != set(expected_params) or any(type(params[name]) is not int or params[name] != expected_params[name] for name in expected_params):
                raise ValueError('candidate parameters differ from design')
        if [row['seed'] for row in candidate['outcomes']] != seeds:
            raise ValueError(f'candidate {index} seed order differs')
        for row in candidate['outcomes']:
            raw = row['seed']
            if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
                raise ValueError('seed must be decimal text')
            seed = int(raw)
            if not 0 <= seed < 2**64 or str(seed) != raw:
                raise ValueError('seed must be canonical u64 text')
            key = (params['density'], params['threshold'], seed)
            if key not in cache:
                model = abmseed.Schelling(evaluation['width'], evaluation['height'], key[0], key[1], seed)
                cache[key] = model.step(evaluation['steps'])
            recorded = json.dumps(row['statistics'], sort_keys=True, separators=(',', ':'), allow_nan=False)
            expected = json.dumps(cache[key], sort_keys=True, separators=(',', ':'), allow_nan=False)
            if recorded != expected:
                raise ValueError(f'candidate {index} seed {raw} statistics differ')
            checked += 1
    if not seen:
        raise ValueError('evaluation has no candidates')
    return {'format_version':1, 'engine_version':abmseed.__version__, 'candidates':len(seen), 'outcomes':checked, 'simulations':len(cache)}


def main():
    json.dump(verify(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
