"""Summarize distinct model parameters after rounding design samples down."""
import json
import math
import sys
from .digest import load_json
from collections import Counter
from .validate_design import validate_design


def coverage(design):
    bounds = validate_design(design)
    if set(bounds) != {'density', 'threshold'}:
        raise ValueError('design must contain density and threshold')
    pairs = []
    for point in design['points']:
        if any(not 0 <= point[name] < 101 for name in bounds):
            raise ValueError('point outside model parameter range')
        pairs.append((math.floor(point['density']), math.floor(point['threshold'])))
    counts = Counter(pairs)
    return {'format_version':1, 'samples':len(pairs), 'unique_parameter_pairs':len(counts),
            'duplicate_pairs':len(pairs)-len(counts),
            'pairs':[{'density':a,'threshold':b,'count':n} for (a,b),n in sorted(counts.items())]}


def main():
    json.dump(coverage(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
