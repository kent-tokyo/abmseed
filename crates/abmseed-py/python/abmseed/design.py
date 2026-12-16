"""Bounded, reproducible parameter designs for Python experiments.

Random designs use Python's random.Random. Save the seed, Python version and
parameters when exact replay across environments matters.
"""
from __future__ import annotations

import itertools
import math
import random
import re
from typing import Any

_MAX_ROWS = 10_000
_MAX_DIMS = 20
_MAX_CELLS = 200_000
_LIMIT = 1e100
_I64_MIN = -(2**63)
_I64_MAX = 2**63 - 1
_U64_MAX = 2**64 - 1
_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')


def _number(value: Any, name: str) -> float:
    if type(value) not in (int, float):
        raise ValueError(f'invalid {name}')
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f'invalid {name}') from None
    if not math.isfinite(number) or abs(number) > _LIMIT or (type(value) is int and int(number) != value):
        raise ValueError(f'invalid {name}')
    return number


def _int(value: Any, low: int, high: int, name: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'invalid {name}')
    return value


def _seed(value: Any) -> int:
    if type(value) is int:
        return _int(value, 0, _U64_MAX, 'seed')
    if not isinstance(value, str) or not re.fullmatch(r'0|[1-9][0-9]{0,19}', value):
        raise ValueError('invalid seed')
    return _int(int(value), 0, _U64_MAX, 'seed')


def _random(seed: Any) -> random.Random:
    return random.Random(_seed(seed))


def _count(value: Any) -> int:
    return _int(value, 1, _MAX_ROWS, 'count')


def _work(rows: int, dims: int) -> None:
    if rows > _MAX_ROWS or rows * dims > _MAX_CELLS:
        raise ValueError('design exceeds resource limits')


def linear_axis(start: float, stop: float, count: int) -> list[float]:
    a, b, n = _number(start, 'start'), _number(stop, 'stop'), _count(count)
    if n == 1:
        return [a]
    result = [a + (b - a) * i / (n - 1) for i in range(n)]
    result[0], result[-1] = a, b
    return result


def geometric_axis(start: float, stop: float, count: int) -> list[float]:
    a, b, n = _number(start, 'start'), _number(stop, 'stop'), _count(count)
    if a <= 0 or b <= 0:
        raise ValueError('geometric endpoints must be positive')
    if n == 1:
        return [a]
    lo, hi = math.log(a), math.log(b)
    result = [math.exp(lo + (hi - lo) * i / (n - 1)) for i in range(n)]
    result[0], result[-1] = a, b
    if any(not math.isfinite(x) or x <= 0 for x in result):
        raise ValueError('geometric values are not representable')
    return result


def log_axis(start_exponent: float, stop_exponent: float, count: int, *, base: float = 10) -> list[float]:
    base = _number(base, 'base')
    if base <= 0 or base == 1:
        raise ValueError('base must be positive and not one')
    exponents = linear_axis(start_exponent, stop_exponent, count)
    try:
        result = [base ** exponent for exponent in exponents]
    except OverflowError:
        raise ValueError('logarithmic values are not representable') from None
    if any(not math.isfinite(x) or x <= 0 for x in result):
        raise ValueError('logarithmic values are not representable')
    return result


def integer_axis(start: int, stop: int, step: int = 1) -> list[int]:
    start = _int(start, _I64_MIN, _I64_MAX, 'start')
    stop = _int(stop, _I64_MIN, _I64_MAX, 'stop')
    step = _int(step, _I64_MIN, _I64_MAX, 'step')
    if step == 0 or (stop > start and step < 0) or (stop < start and step > 0):
        raise ValueError('step must point toward stop')
    n = abs(stop - start) // abs(step) + 1
    _work(n, 1)
    return [start + i * step for i in range(n)]


def _scalar(value: Any) -> Any:
    if value is None or type(value) is bool:
        return value
    if type(value) is str:
        if len(value) > 128:
            raise ValueError('category is too long')
        return value
    if type(value) is int:
        return _int(value, _I64_MIN, _I64_MAX, 'integer category')
    if type(value) is float:
        return _number(value, 'float category')
    raise ValueError('categories must be JSON scalar values')


def categorical_axis(values: list[Any]) -> list[Any]:
    if not isinstance(values, list) or not 1 <= len(values) <= _MAX_ROWS:
        raise ValueError('invalid categorical axis')
    clean = [_scalar(v) for v in values]
    if len({(type(v), v) for v in clean}) != len(clean):
        raise ValueError('duplicate categorical value')
    return clean


def _axes(axes: dict[str, list[Any]]) -> dict[str, list[Any]]:
    if not isinstance(axes, dict) or not 1 <= len(axes) <= _MAX_DIMS:
        raise ValueError('expected 1 to 20 named axes')
    result = {}
    for name, values in axes.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise ValueError('invalid axis name')
        result[name] = categorical_axis(values)
    return result


def _bounds(bounds: dict[str, tuple[float, float] | list[float]]) -> dict[str, tuple[float, float]]:
    if not isinstance(bounds, dict) or not 1 <= len(bounds) <= _MAX_DIMS:
        raise ValueError('expected 1 to 20 bounds')
    result = {}
    for name, pair in bounds.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name) or not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('invalid bound')
        low, high = _number(pair[0], 'lower bound'), _number(pair[1], 'upper bound')
        if low >= high:
            raise ValueError('lower bound must be less than upper bound')
        result[name] = (low, high)
    return result


def cartesian_grid(axes: dict[str, list[Any]]) -> list[dict[str, Any]]:
    clean = _axes(axes)
    n = math.prod(len(v) for v in clean.values())
    _work(n, len(clean))
    return [dict(zip(clean, row)) for row in itertools.product(*clean.values())]


def zipped_design(axes: dict[str, list[Any]]) -> list[dict[str, Any]]:
    clean = _axes(axes)
    if len({len(v) for v in clean.values()}) != 1:
        raise ValueError('zipped axes must have equal lengths')
    _work(len(next(iter(clean.values()))), len(clean))
    return [dict(zip(clean, row)) for row in zip(*clean.values())]


def one_at_a_time(axes: dict[str, list[Any]], baseline: dict[str, Any]) -> list[dict[str, Any]]:
    clean = _axes(axes)
    if not isinstance(baseline, dict) or set(baseline) != set(clean):
        raise ValueError('baseline must specify every axis')
    base = {name: _scalar(baseline[name]) for name in clean}
    for name, options in clean.items():
        if not any(type(base[name]) is type(v) and base[name] == v for v in options):
            raise ValueError('baseline value is not on its axis')
    _work(1 + sum(len(options) - 1 for options in clean.values()), len(clean))
    rows = [base.copy()]
    for name, options in clean.items():
        for value in options:
            if type(base[name]) is type(value) and base[name] == value:
                continue
            row = base.copy()
            row[name] = value
            rows.append(row)
    _work(len(rows), len(clean))
    return rows


def two_level_factorial(bounds: dict[str, tuple[float, float] | list[float]]) -> list[dict[str, float]]:
    clean = _bounds(bounds)
    _work(2 ** len(clean), len(clean))
    return [dict(zip(clean, row)) for row in itertools.product(*clean.values())]


def center_point(bounds: dict[str, tuple[float, float] | list[float]]) -> dict[str, float]:
    clean = _bounds(bounds)
    result = {name: low + (high - low) / 2 for name, (low, high) in clean.items()}
    if any(not low < result[name] < high for name, (low, high) in clean.items()):
        raise ValueError('bounds have insufficient precision for a center point')
    return result


def axial_points(bounds: dict[str, tuple[float, float] | list[float]]) -> list[dict[str, float]]:
    clean = _bounds(bounds)
    center = center_point(clean)
    rows = []
    for name, pair in clean.items():
        for value in pair:
            row = center.copy()
            row[name] = value
            rows.append(row)
    _work(len(rows), len(clean))
    return rows


def face_centered_composite(bounds: dict[str, tuple[float, float] | list[float]]) -> list[dict[str, float]]:
    clean = _bounds(bounds)
    if len(clean) < 2:
        raise ValueError('at least two factors required')
    _work(2 ** len(clean) + 2 * len(clean) + 1, len(clean))
    return two_level_factorial(clean) + axial_points(clean) + [center_point(clean)]


def box_behnken(bounds: dict[str, tuple[float, float] | list[float]]) -> list[dict[str, float]]:
    clean = _bounds(bounds)
    names = list(clean)
    if len(names) < 3:
        raise ValueError('at least three factors required')
    _work(2 * len(names) * (len(names) - 1) + 1, len(names))
    center = center_point(clean)
    rows = []
    for i, j in itertools.combinations(range(len(names)), 2):
        for left, right in itertools.product(clean[names[i]], clean[names[j]]):
            row = center.copy()
            row[names[i]], row[names[j]] = left, right
            rows.append(row)
    return rows + [center]


def simplex_lattice(dimensions: int, divisions: int) -> list[tuple[float, ...]]:
    dim = _int(dimensions, 1, 10, 'dimensions')
    n = _int(divisions, 1, 100, 'divisions')
    _work(math.comb(n + dim - 1, dim - 1), dim)
    def compositions(total: int, parts: int):
        if parts == 1:
            yield (total,)
        else:
            for first in range(total + 1):
                for rest in compositions(total - first, parts - 1):
                    yield (first,) + rest
    return [tuple(value / n for value in row) for row in compositions(n, dim)]


def uniform_design(bounds: dict[str, tuple[float, float] | list[float]], count: int, seed: int | str) -> list[dict[str, float]]:
    clean, n, rng = _bounds(bounds), _count(count), _random(seed)
    _work(n, len(clean))
    return [{name: low + (high - low) * rng.random() for name, (low, high) in clean.items()} for _ in range(n)]


def log_uniform_design(bounds: dict[str, tuple[float, float] | list[float]], count: int, seed: int | str) -> list[dict[str, float]]:
    clean, n, rng = _bounds(bounds), _count(count), _random(seed)
    if any(low <= 0 for low, _ in clean.values()):
        raise ValueError('log-uniform bounds must be positive')
    _work(n, len(clean))
    rows = []
    for _ in range(n):
        row = {}
        for name, (low, high) in clean.items():
            value = math.exp(math.log(low) + (math.log(high) - math.log(low)) * rng.random())
            if value <= 0 or not math.isfinite(value):
                raise ValueError('sample is not representable')
            row[name] = min(high, max(low, value))
        rows.append(row)
    return rows


def integer_random_design(bounds: dict[str, tuple[int, int] | list[int]], count: int, seed: int | str) -> list[dict[str, int]]:
    if not isinstance(bounds, dict) or not 1 <= len(bounds) <= _MAX_DIMS:
        raise ValueError('expected 1 to 20 integer bounds')
    clean = {}
    for name, pair in bounds.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name) or not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('invalid integer bound')
        low, high = _int(pair[0], _I64_MIN, _I64_MAX, 'lower'), _int(pair[1], _I64_MIN, _I64_MAX, 'upper')
        if low > high:
            raise ValueError('lower exceeds upper')
        clean[name] = (low, high)
    n, rng = _count(count), _random(seed)
    _work(n, len(clean))
    return [{name: rng.randint(low, high) for name, (low, high) in clean.items()} for _ in range(n)]


def categorical_random_design(axes: dict[str, list[Any]], count: int, seed: int | str) -> list[dict[str, Any]]:
    clean, n, rng = _axes(axes), _count(count), _random(seed)
    _work(n, len(clean))
    return [{name: rng.choice(values) for name, values in clean.items()} for _ in range(n)]


def latin_hypercube(bounds: dict[str, tuple[float, float] | list[float]], count: int, seed: int | str) -> list[dict[str, float]]:
    clean, n, rng = _bounds(bounds), _count(count), _random(seed)
    _work(n, len(clean))
    rows: list[dict[str, float]] = [{} for _ in range(n)]
    for name, (low, high) in clean.items():
        strata = list(range(n))
        rng.shuffle(strata)
        for i, stratum in enumerate(strata):
            value = low + (high - low) * ((stratum + rng.random()) / n)
            # Fail if floating-point resolution destroys the promised stratum.
            actual = min(n - 1, int((value - low) / (high - low) * n))
            if value < low or value > high or actual != stratum:
                raise ValueError('bounds have insufficient resolution for requested strata')
            rows[i][name] = value
    return rows


def antithetic_uniform(bounds: dict[str, tuple[float, float] | list[float]], pairs: int, seed: int | str) -> list[dict[str, float]]:
    clean, n, rng = _bounds(bounds), _count(pairs), _random(seed)
    _work(2 * n, len(clean))
    result = []
    for _ in range(n):
        first, second = {}, {}
        for name, (low, high) in clean.items():
            value = rng.random()
            first[name] = low + (high - low) * value
            second[name] = low + (high - low) * (1 - value)
        result.extend((first, second))
    return result


def holdout_indices(count: int, validation_count: int, seed: int | str) -> dict[str, list[int]]:
    n = _int(count, 2, _MAX_ROWS, 'count')
    size = _int(validation_count, 1, n - 1, 'validation count')
    selected = set(_random(seed).sample(range(n), size))
    return {'train': [i for i in range(n) if i not in selected], 'validation': sorted(selected)}


def kfold_indices(count: int, folds: int, seed: int | str) -> list[dict[str, list[int]]]:
    n = _int(count, 2, _MAX_ROWS, 'count')
    k = _int(folds, 2, n, 'folds')
    _work(k, n)
    order = list(range(n))
    _random(seed).shuffle(order)
    result = []
    start = 0
    for i in range(k):
        length = n // k + (i < n % k)
        selected = set(order[start:start + length])
        result.append({'train': [j for j in range(n) if j not in selected], 'validation': sorted(selected)})
        start += length
    return result


def with_seeds(design: list[dict[str, Any]], seeds: list[int | str]) -> list[dict[str, Any]]:
    if not isinstance(design, list) or not 1 <= len(design) <= _MAX_ROWS or not isinstance(seeds, list) or not 1 <= len(seeds) <= _MAX_ROWS:
        raise ValueError('design and seeds must be nonempty lists')
    normalized = [str(_seed(seed)) for seed in seeds]
    if len(set(normalized)) != len(normalized):
        raise ValueError('seeds must be distinct')
    clean = []
    for row in design:
        if not isinstance(row, dict) or not 1 <= len(row) <= _MAX_DIMS or any(not isinstance(k, str) or not _NAME.fullmatch(k) for k in row):
            raise ValueError('invalid parameter row')
        clean.append({key: _scalar(value) for key, value in row.items()})
    _work(len(clean) * len(normalized), max(len(row) for row in clean))
    return [{'parameters': row.copy(), 'seed': seed} for row in clean for seed in normalized]
