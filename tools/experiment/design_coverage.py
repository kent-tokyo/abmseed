"""Report the represented cells and duplicate parameter combinations.

Each continuous value is assigned to its position among N equal-width cells.
Floating-point rounding can collapse distinct sampled values into one cell;
this report describes the serialized coordinates rather than the random draws.
"""
import json
import math
import sys
from .digest import load_json
from .validate_design import validate_design


def coverage(design):
    bounds = validate_design(design)
    points = design['points']
    count = len(points)
    axes = {}
    for name, (low, high) in bounds.items():
        scale = max(abs(low), abs(high), 1.0)
        lo, hi = low / scale, high / scale
        span = hi - lo
        if span == 0:
            axes[name] = {'representable': False, 'occupied': None, 'missing': None}
            continue
        cells = {min(count - 1, max(0, int((p[name] / scale - lo) / span * count))) for p in points}
        axes[name] = {'representable': True, 'occupied': len(cells), 'missing': count - len(cells)}
    tuples = {tuple(point[name] for name in bounds) for point in points}
    return {'format_version': 1, 'points': count, 'duplicate_points': count - len(tuples), 'dimensions': axes}


def main():
    json.dump(coverage(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
