"""Generate a seeded Latin hypercube design from a JSON specification.

Each dimension must have a unique name and finite, increasing numeric bounds.
One uniform point is sampled from each of the equally sized strata in every
dimension. The Python implementation and version are saved with the design.
"""
import math
import platform
import random
import sys
from .cli_output import write_json
from .digest import load_json


def _integer(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return value


def design(spec):
    count = _integer(spec['samples'], 'samples')
    seed = _integer(spec['seed'], 'seed')
    if count <= 0 or count > 2**53 or not 0 <= seed < 2**64:
        raise ValueError('invalid samples or seed')
    dimensions = spec['dimensions']
    if not isinstance(dimensions, list) or not dimensions:
        raise ValueError('at least one dimension is required')
    if count * len(dimensions) > 1_000_000:
        raise ValueError('design exceeds one million sampled values')
    axes = []
    for item in dimensions:
        name, low, high = item['name'], item['lower'], item['upper']
        if not isinstance(name, str) or not name or any(a[0] == name for a in axes):
            raise ValueError('dimension names must be nonempty and unique')
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (low, high)):
            raise ValueError('bounds must be finite numbers')
        try:
            low, high = float(low), float(high)
        except OverflowError as exc:
            raise ValueError('bounds must be finite numbers') from exc
        if not math.isfinite(low) or not math.isfinite(high) or low >= high:
            raise ValueError('bounds must be finite and strictly increasing')
        axes.append((name, low, high))
    rng = random.Random(seed)
    columns = []
    for _, low, high in axes:
        strata = list(range(count))
        rng.shuffle(strata)
        values = []
        for stratum in strata:
            u = (stratum + rng.random()) / count
            value = (1.0 - u) * low + u * high
            values.append(max(low, min(math.nextafter(high, low), value)))
        columns.append(values)
    return {'format_version': 1, 'sampler': 'python-random-latin-hypercube-v1',
            'python_implementation': platform.python_implementation(),
            'python_version': platform.python_version(), 'seed': str(seed),
            'dimensions': [{'name': n, 'lower': a, 'upper': b} for n, a, b in axes],
            'points': [dict(zip((a[0] for a in axes), row)) for row in zip(*columns)]}


def main():
    write_json(design(load_json(sys.stdin)), sys.stdout)


if __name__ == '__main__':
    main()
