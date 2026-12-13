"""Validate the shape and bounds of a serialized Latin hypercube design."""
import math
from .record_version import is_version_one


def validate_design(design):
    if not isinstance(design, dict) or not is_version_one(design.get('format_version')) or design.get('sampler') != 'python-random-latin-hypercube-v1':
        raise ValueError('unsupported design format')
    dimensions, points = design.get('dimensions'), design.get('points')
    if not isinstance(dimensions, list) or not dimensions or not isinstance(points, list) or not points:
        raise ValueError('design needs dimensions and points')
    def finite(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        try:
            return math.isfinite(value)
        except OverflowError:
            return False
    bounds = {}
    for axis in dimensions:
        if not isinstance(axis, dict) or not {'name','lower','upper'} <= axis.keys():
            raise ValueError('invalid dimension')
        name, lower, upper = axis['name'], axis['lower'], axis['upper']
        if not isinstance(name, str) or not name or name in bounds:
            raise ValueError('dimension names must be nonempty and unique')
        if any(not finite(v) for v in (lower, upper)) or lower >= upper:
            raise ValueError('invalid dimension bounds')
        bounds[name] = (lower, upper)
    for index, point in enumerate(points):
        if not isinstance(point, dict) or set(point) != set(bounds):
            raise ValueError(f'point {index} has unexpected parameters')
        for name, (lower, upper) in bounds.items():
            value = point[name]
            if not finite(value) or not lower <= value < upper:
                raise ValueError(f'point {index} lies outside {name} bounds')
    return bounds
