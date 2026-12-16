"""Cartesian 2D geometry helpers with exact rational incidence predicates.

Inputs are finite Python ints/floats. Segment and polygon incidence decisions
use exact rational representations of those inputs, not an arbitrary epsilon.
"""
from __future__ import annotations

from fractions import Fraction
import math
from typing import Any

_MAX_POINTS = 10_000
_LIMIT_INT = 10**100
_LIMIT_FLOAT = 1e100
_Point = tuple[Fraction, Fraction]


def _number(value: Any) -> Fraction:
    if type(value) is int:
        if abs(value) > _LIMIT_INT:
            raise ValueError('number magnitude exceeds 1e100')
        return Fraction(value)
    if type(value) is float and math.isfinite(value) and abs(value) <= _LIMIT_FLOAT:
        return Fraction.from_float(value)
    raise ValueError('expected a finite number with magnitude at most 1e100')


def _point(value: Any) -> _Point:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError('point must contain two coordinates')
    return _number(value[0]), _number(value[1])


def _points(values: Any, minimum: int) -> list[_Point]:
    if not isinstance(values, list) or not minimum <= len(values) <= _MAX_POINTS:
        raise ValueError('invalid number of points')
    return [_point(value) for value in values]


def _out(value: Fraction) -> float | None:
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) and (number != 0 or value == 0) else None


def _point_out(point: _Point) -> tuple[float, float]:
    x, y = _out(point[0]), _out(point[1])
    if x is None or y is None:
        raise ValueError('point coordinate is not representable as a float')
    return x, y


def _add(a: _Point, b: _Point) -> _Point: return a[0] + b[0], a[1] + b[1]
def _sub(a: _Point, b: _Point) -> _Point: return a[0] - b[0], a[1] - b[1]
def _scale(a: _Point, factor: Fraction) -> _Point: return a[0] * factor, a[1] * factor
def _dot(a: _Point, b: _Point) -> Fraction: return a[0] * b[0] + a[1] * b[1]
def _cross(a: _Point, b: _Point) -> Fraction: return a[0] * b[1] - a[1] * b[0]


def _hypot(value: _Point) -> float | None:
    x, y = float(value[0]), float(value[1])
    result = math.hypot(x, y)
    if not math.isfinite(result) or (result == 0 and value != (0, 0)):
        return None
    return result


def add(left: tuple[float, float], right: tuple[float, float]) -> tuple[float, float]:
    return _point_out(_add(_point(left), _point(right)))


def subtract(left: tuple[float, float], right: tuple[float, float]) -> tuple[float, float]:
    return _point_out(_sub(_point(left), _point(right)))


def scale(vector: tuple[float, float], factor: float) -> tuple[float, float]:
    return _point_out(_scale(_point(vector), _number(factor)))


def dot(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    return _out(_dot(_point(left), _point(right)))


def cross(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    return _out(_cross(_point(left), _point(right)))


def magnitude(vector: tuple[float, float]) -> float | None:
    return _hypot(_point(vector))


def normalize(vector: tuple[float, float]) -> tuple[float, float] | None:
    value = _point(vector)
    if value == (0, 0):
        return None
    # Scale before division so very small or very large vectors remain usable.
    factor = max(abs(value[0]), abs(value[1]))
    x, y = float(value[0] / factor), float(value[1] / factor)
    if (x == 0 and value[0] != 0) or (y == 0 and value[1] != 0):
        return None
    length = math.hypot(x, y)
    return x / length, y / length


def distance(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    return _hypot(_sub(_point(left), _point(right)))


def distance_squared(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    delta = _sub(_point(left), _point(right))
    return _out(_dot(delta, delta))


def manhattan_distance(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    delta = _sub(_point(left), _point(right))
    return _out(abs(delta[0]) + abs(delta[1]))


def chebyshev_distance(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    delta = _sub(_point(left), _point(right))
    return _out(max(abs(delta[0]), abs(delta[1])))


def signed_angle(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    a, b = _point(left), _point(right)
    if a == (0, 0) or b == (0, 0):
        return None
    cross_value, dot_value = _cross(a, b), _dot(a, b)
    if cross_value == 0 and dot_value < 0:
        return math.pi
    # Normalize both arguments jointly before float conversion to avoid
    # overflowing or underflowing their cross and dot products.
    factor = max(abs(cross_value), abs(dot_value))
    result = math.atan2(float(cross_value / factor), float(dot_value / factor))
    return None if result == 0 and cross_value != 0 and dot_value > 0 else result


def angle_between(left: tuple[float, float], right: tuple[float, float]) -> float | None:
    angle = signed_angle(left, right)
    return None if angle is None else abs(angle)


def translate(point: tuple[float, float], offset: tuple[float, float]) -> tuple[float, float]:
    return _point_out(_add(_point(point), _point(offset)))


def rotate(point: tuple[float, float], radians: float, *, origin: tuple[float, float] = (0, 0)) -> tuple[float, float]:
    p, center = _point(point), _point(origin)
    angle = _number(radians)
    if abs(angle) > 1_000_000:
        raise ValueError('rotation exceeds angle limit')
    dx, dy = _sub(p, center)
    cosine, sine = math.cos(float(angle)), math.sin(float(angle))
    x = math.fsum((float(center[0]), float(dx) * cosine, -float(dy) * sine))
    y = math.fsum((float(center[1]), float(dx) * sine, float(dy) * cosine))
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError('rotation is not representable')
    return x, y


def interpolate(start: tuple[float, float], end: tuple[float, float], fraction: float) -> tuple[float, float]:
    a, b, t = _point(start), _point(end), _number(fraction)
    if not 0 <= t <= 1:
        raise ValueError('fraction must be in [0, 1]')
    return _point_out(_add(a, _scale(_sub(b, a), t)))


def orientation(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> int:
    p, q, r = _point(a), _point(b), _point(c)
    value = _cross(_sub(q, p), _sub(r, p))
    return (value > 0) - (value < 0)


def _project(p: _Point, a: _Point, b: _Point) -> _Point:
    direction = _sub(b, a)
    denominator = _dot(direction, direction)
    if not denominator:
        return a
    position = _dot(_sub(p, a), direction) / denominator
    position = max(Fraction(0), min(Fraction(1), position))
    return _add(a, _scale(direction, position))


def project_to_segment(point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]) -> tuple[float, float]:
    return _point_out(_project(_point(point), _point(start), _point(end)))


def point_segment_distance(point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]) -> float | None:
    p, a, b = _point(point), _point(start), _point(end)
    return _hypot(_sub(p, _project(p, a, b)))


def _on_segment(p: _Point, a: _Point, b: _Point) -> bool:
    return _cross(_sub(b, a), _sub(p, a)) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _intersection(a: _Point, b: _Point, c: _Point, d: _Point) -> tuple[str, Any]:
    if a == b:
        return ('point', a) if _on_segment(a, c, d) else ('none', None)
    if c == d:
        return ('point', c) if _on_segment(c, a, b) else ('none', None)
    r, s = _sub(b, a), _sub(d, c)
    denominator = _cross(r, s)
    delta = _sub(c, a)
    if denominator:
        t = _cross(delta, s) / denominator
        u = _cross(delta, r) / denominator
        return ('point', _add(a, _scale(r, t))) if 0 <= t <= 1 and 0 <= u <= 1 else ('none', None)
    if _cross(delta, r):
        return 'none', None
    lower, upper = max(min(a, b), min(c, d)), min(max(a, b), max(c, d))
    if lower > upper:
        return 'none', None
    return ('point', lower) if lower == upper else ('overlap', (lower, upper))


def segment_intersection(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> dict[str, Any]:
    kind, value = _intersection(_point(a), _point(b), _point(c), _point(d))
    return {'kind': kind, 'point': _point_out(value) if kind == 'point' else None,
            'overlap': [_point_out(value[0]), _point_out(value[1])] if kind == 'overlap' else None}


def segments_intersect(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> bool:
    return _intersection(_point(a), _point(b), _point(c), _point(d))[0] != 'none'


def _length(points: list[_Point], close: bool) -> float | None:
    pairs = list(zip(points, points[1:]))
    if close:
        pairs.append((points[-1], points[0]))
    lengths = [_hypot(_sub(b, a)) for a, b in pairs]
    return None if any(value is None for value in lengths) else math.fsum(lengths)


def polyline_length(points: list[tuple[float, float]]) -> float | None:
    return _length(_points(points, 2), False)


def polygon_perimeter(points: list[tuple[float, float]]) -> float | None:
    return _length(_points(points, 3), True)


def _twice_area(points: list[_Point]) -> Fraction:
    return sum((_cross(a, b) for a, b in zip(points, points[1:] + points[:1])), Fraction(0))


def polygon_signed_area(points: list[tuple[float, float]]) -> float | None:
    return _out(_twice_area(_points(points, 3)) / 2)


def polygon_area(points: list[tuple[float, float]]) -> float | None:
    return _out(abs(_twice_area(_points(points, 3))) / 2)


def polygon_centroid(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    vertices = _points(points, 3)
    area2 = _twice_area(vertices)
    if not area2:
        return None
    pairs = list(zip(vertices, vertices[1:] + vertices[:1]))
    x = sum(((a[0] + b[0]) * _cross(a, b) for a, b in pairs), Fraction(0)) / (3 * area2)
    y = sum(((a[1] + b[1]) * _cross(a, b) for a, b in pairs), Fraction(0)) / (3 * area2)
    return _point_out((x, y))


def point_in_polygon(point: tuple[float, float], polygon: list[tuple[float, float]]) -> str:
    """Return 'inside', 'boundary' or 'outside' using even-odd fill."""
    p, vertices = _point(point), _points(polygon, 3)
    inside = False
    for a, b in zip(vertices, vertices[1:] + vertices[:1]):
        if _on_segment(p, a, b):
            return 'boundary'
        if (a[1] > p[1]) != (b[1] > p[1]):
            crossing_x = a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if p[0] < crossing_x:
                inside = not inside
    return 'inside' if inside else 'outside'


def bounding_box(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    pts = _points(points, 1)
    x0, y0 = _point_out((min(p[0] for p in pts), min(p[1] for p in pts)))
    x1, y1 = _point_out((max(p[0] for p in pts), max(p[1] for p in pts)))
    return x0, y0, x1, y1


def _box(value: Any) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError('box must be [xmin, ymin, xmax, ymax]')
    x0, y0, x1, y1 = (_number(v) for v in value)
    if x0 > x1 or y0 > y1:
        raise ValueError('invalid box ordering')
    return x0, y0, x1, y1


def box_contains(box: tuple[float, float, float, float], point: tuple[float, float]) -> bool:
    x0, y0, x1, y1 = _box(box)
    x, y = _point(point)
    return x0 <= x <= x1 and y0 <= y <= y1


def _box_intersection(left: Any, right: Any) -> tuple[Fraction, Fraction, Fraction, Fraction] | None:
    a, b = _box(left), _box(right)
    result = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return None if result[0] > result[2] or result[1] > result[3] else result


def box_intersection(left: tuple[float, float, float, float], right: tuple[float, float, float, float]) -> tuple[float, float, float, float] | None:
    value = _box_intersection(left, right)
    if value is None:
        return None
    x0, y0 = _point_out((value[0], value[1]))
    x1, y1 = _point_out((value[2], value[3]))
    return x0, y0, x1, y1


def boxes_intersect(left: tuple[float, float, float, float], right: tuple[float, float, float, float]) -> bool:
    return _box_intersection(left, right) is not None
