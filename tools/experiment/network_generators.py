"""Bounded, reproducible generators for undirected network snapshots."""
import json
import math
import platform
import random
import sys

import abmseed
from . import network_snapshot as ns
from .digest import canonical, load_json, verify, wrap

MAX_NODES = 10_000
MAX_EDGES = 250_000
MAX_CANDIDATES = 1_000_000
MAX_REWIRING_WORK = 10_000_000


def _int(value, name, low=0, high=MAX_NODES):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer from {low} to {high}')
    return value


def _budget(nodes, edges):
    if nodes > MAX_NODES or edges > MAX_EDGES:
        raise ValueError('graph exceeds generator node or edge limit')


def _snapshot(nodes, edges):
    _budget(nodes, len(edges))
    return ns.create(False, nodes, [], [list(e) for e in sorted(edges)])


def _edge(edges, a, b):
    if a == b:
        raise ValueError('self edge')
    edges.add((min(a, b), max(a, b)))


def _path_edges(nodes, *, closed=False):
    """Create normalized edges along a sequence, optionally closing the path."""
    edges = {(min(a, b), max(a, b)) for a, b in zip(nodes, nodes[1:])}
    if closed:
        a, b = nodes[-1], nodes[0]
        edges.add((min(a, b), max(a, b)))
    return edges


def _clique_edges(nodes):
    """Create normalized edges for every pair in an ordered node sequence."""
    return {(a, b) for i, a in enumerate(nodes) for b in nodes[i + 1:]}


def _seed(seed):
    return _int(seed, 'seed', 0, 2**64 - 1)


def _probability(p):
    if type(p) not in (int, float):
        raise ValueError('probability must be finite and between 0 and 1')
    try:
        valid = math.isfinite(p) and 0 <= p <= 1
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError('probability must be finite and between 0 and 1')
    return p


def empty(n):
    _int(n, 'n')
    return _snapshot(n, set())


def path(n):
    _int(n, 'n')
    return _snapshot(n, _path_edges(range(n)))


def cycle(n):
    _int(n, 'n', 3)
    return _snapshot(n, _path_edges(range(n), closed=True))


def complete(n):
    _int(n, 'n')
    _budget(n, n * (n - 1) // 2)
    return _snapshot(n, _clique_edges(range(n)))


def star(leaves):
    _int(leaves, 'leaves', 0, MAX_NODES - 1)
    return _snapshot(leaves + 1, {(0, i) for i in range(1, leaves + 1)})


def wheel(n):
    _int(n, 'n', 4)
    edges = {(0, i) for i in range(1, n)}
    for i in range(1, n):
        _edge(edges, i, 1 + i % (n - 1))
    return _snapshot(n, edges)


def complete_bipartite(left, right):
    _int(left, 'left')
    _int(right, 'right')
    _budget(left + right, left * right)
    return _snapshot(left + right, {(a, b) for a in range(left) for b in range(left, left + right)})


def complete_multipartite(sizes):
    if type(sizes) is not list or not sizes:
        raise ValueError('sizes must be a nonempty array')
    for size in sizes:
        _int(size, 'partition size', 1)
    n = sum(sizes)
    edges_count = (n * n - sum(s * s for s in sizes)) // 2
    _budget(n, edges_count)
    edges = set()
    offset = 0
    for size in sizes:
        edges.update((a, b) for a in range(offset, offset + size) for b in range(offset + size, n))
        offset += size
    return _snapshot(n, edges)


def grid(rows, columns):
    _int(rows, 'rows', 1)
    _int(columns, 'columns', 1)
    n = rows * columns
    _budget(n, rows * (columns - 1) + columns * (rows - 1))
    edges = set()
    for r in range(rows):
        for c in range(columns):
            node = r * columns + c
            if r + 1 < rows:
                _edge(edges, node, node + columns)
            if c + 1 < columns:
                _edge(edges, node, node + 1)
    return _snapshot(n, edges)


def toroidal_grid(rows, columns):
    _int(rows, 'rows', 3)
    _int(columns, 'columns', 3)
    n = rows * columns
    _budget(n, 2 * n)
    edges = set()
    for r in range(rows):
        for c in range(columns):
            node = r * columns + c
            _edge(edges, node, ((r + 1) % rows) * columns + c)
            _edge(edges, node, r * columns + (c + 1) % columns)
    return _snapshot(n, edges)


def ladder(rungs):
    _int(rungs, 'rungs', 1)
    n = 2 * rungs
    _budget(n, 3 * rungs - 2)
    edges = {(i, i + rungs) for i in range(rungs)}
    edges.update(_path_edges(range(rungs)))
    edges.update(_path_edges(range(rungs, n)))
    return _snapshot(n, edges)


def circular_ladder(rungs):
    _int(rungs, 'rungs', 3)
    _budget(2 * rungs, 3 * rungs)
    edges = _path_edges(range(rungs), closed=True)
    edges.update(_path_edges(range(rungs, 2 * rungs), closed=True))
    edges.update((i, i + rungs) for i in range(rungs))
    return _snapshot(2 * rungs, edges)


def balanced_tree(branching, height):
    _int(branching, 'branching', 1)
    _int(height, 'height', 0, MAX_NODES)
    level, n = 1, 0
    for _ in range(height + 1):
        n += level
        if n > MAX_NODES:
            raise ValueError('graph exceeds generator node or edge limit')
        level *= branching
    return _snapshot(n, {((i - 1) // branching, i) for i in range(1, n)})


def binary_tree(height):
    return balanced_tree(2, height)


def ring_lattice(n, degree):
    _int(n, 'n', 3)
    _int(degree, 'degree', 0, n - 1)
    if degree % 2:
        raise ValueError('degree must be even')
    _budget(n, n * degree // 2)
    edges = set()
    for a in range(n):
        for step in range(1, degree // 2 + 1):
            _edge(edges, a, (a + step) % n)
    return _snapshot(n, edges)


def hypercube(dimension):
    _int(dimension, 'dimension', 0, 13)
    n = 1 << dimension
    _budget(n, n * dimension // 2)
    return _snapshot(n, {(a, a ^ (1 << bit)) for a in range(n) for bit in range(dimension) if a < (a ^ (1 << bit))})


def barbell(clique_size, bridge_nodes):
    _int(clique_size, 'clique_size', 2)
    _int(bridge_nodes, 'bridge_nodes')
    n = 2 * clique_size + bridge_nodes
    _budget(n, clique_size * (clique_size - 1) + bridge_nodes + 1)
    edges = set()
    for start in (0, clique_size + bridge_nodes):
        edges.update(_clique_edges(range(start, start + clique_size)))
    edges.update(_path_edges(range(clique_size - 1, clique_size + bridge_nodes + 1)))
    return _snapshot(n, edges)


def lollipop(clique_size, tail_nodes):
    _int(clique_size, 'clique_size', 2)
    _int(tail_nodes, 'tail_nodes')
    n = clique_size + tail_nodes
    _budget(n, clique_size * (clique_size - 1) // 2 + tail_nodes)
    edges = _clique_edges(range(clique_size))
    edges.update(_path_edges(range(clique_size - 1, n)))
    return _snapshot(n, edges)


def windmill(cliques, clique_size):
    _int(cliques, 'cliques', 1)
    _int(clique_size, 'clique_size', 2)
    n = 1 + cliques * (clique_size - 1)
    _budget(n, cliques * clique_size * (clique_size - 1) // 2)
    edges = set()
    for group in range(cliques):
        nodes = [0] + list(range(1 + group * (clique_size - 1), 1 + (group + 1) * (clique_size - 1)))
        edges.update(_clique_edges(nodes))
    return _snapshot(n, edges)


def friendship(triangles):
    return windmill(triangles, 3)


def _candidates(n):
    if n * (n - 1) // 2 > MAX_CANDIDATES:
        raise ValueError('random graph has too many candidate pairs')
    return [(a, b) for a in range(n) for b in range(a + 1, n)]


def erdos_renyi(n, probability, seed):
    _int(n, 'n')
    _probability(probability)
    rng = random.Random(_seed(seed))
    candidates = _candidates(n)
    edges = set()
    for edge in candidates:
        if rng.random() < probability:
            edges.add(edge)
            if len(edges) > MAX_EDGES:
                raise ValueError('graph exceeds generator node or edge limit')
    return _snapshot(n, edges)


def fixed_edges(n, edges, seed):
    _int(n, 'n')
    _int(edges, 'edges', 0, MAX_EDGES)
    rng = random.Random(_seed(seed))
    candidates = _candidates(n)
    if edges > len(candidates):
        raise ValueError('edge count exceeds possible pairs')
    return _snapshot(n, set(rng.sample(candidates, edges)))


def small_world(n, degree, probability, seed):
    _int(n, 'n', 3)
    _int(degree, 'degree', 0, n - 1)
    _probability(probability)
    rng = random.Random(_seed(seed))
    if degree % 2:
        raise ValueError('degree must be even')
    _budget(n, n * degree // 2)
    if n * n * (degree // 2) > MAX_REWIRING_WORK:
        raise ValueError('rewiring exceeds work limit')
    neighbors = {i: set() for i in range(n)}
    original = [(a, (a + k) % n) for a in range(n) for k in range(1, degree // 2 + 1)]
    for a, b in original:
        neighbors[a].add(b)
        neighbors[b].add(a)
    for a, b in original:
        if rng.random() >= probability:
            continue
        choices = [node for node in range(n) if node != a and node not in neighbors[a]]
        if not choices:
            continue
        target = rng.choice(choices)
        neighbors[a].remove(b)
        neighbors[b].remove(a)
        neighbors[a].add(target)
        neighbors[target].add(a)
    edges = {(a, b) for a in range(n) for b in neighbors[a] if a < b}
    return _snapshot(n, edges)


_NAMES = ('empty', 'path', 'cycle', 'complete', 'star', 'wheel', 'complete_bipartite',
          'complete_multipartite', 'grid', 'toroidal_grid', 'ladder', 'circular_ladder',
          'balanced_tree', 'binary_tree', 'ring_lattice', 'hypercube', 'barbell', 'lollipop',
          'windmill', 'friendship', 'erdos_renyi', 'fixed_edges', 'small_world')
_OPERATIONS = {name: globals()[name] for name in _NAMES}


def generate(name, parameters):
    if type(name) is not str or name not in _OPERATIONS or type(parameters) is not dict:
        raise ValueError('invalid generator request')
    return _OPERATIONS[name](**parameters)


def record(name, parameters):
    snapshot = generate(name, parameters)
    return wrap({'format_version': 1, 'kind': 'network-generator-record',
                 'engine_version': abmseed.__version__, 'python_implementation': platform.python_implementation(),
                 'python_version': platform.python_version(), 'generator': name,
                 'parameters': parameters, 'snapshot': snapshot})


def inspect_record(envelope):
    value = verify(envelope)
    if type(value) is not dict or set(value) != {'format_version', 'kind', 'engine_version',
            'python_implementation', 'python_version', 'generator', 'parameters', 'snapshot'}:
        raise ValueError('invalid generator record')
    if type(value['format_version']) is not int or value['format_version'] != 1 or value['kind'] != 'network-generator-record':
        raise ValueError('unsupported generator record')
    if (value['engine_version'], value['python_implementation'], value['python_version']) != (
            abmseed.__version__, platform.python_implementation(), platform.python_version()):
        raise ValueError('generator runtime differs')
    if canonical(generate(value['generator'], value['parameters'])) != canonical(value['snapshot']):
        raise ValueError('generator replay differs')
    return value


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('generate', 'record', 'inspect'):
        raise SystemExit('usage: python -m tools.experiment.network_generators generate|record|inspect < request.json')
    request = load_json(sys.stdin)
    if sys.argv[1] == 'inspect':
        result = inspect_record(request)
    else:
        result = (generate if sys.argv[1] == 'generate' else record)(**request)
    json.dump(result, sys.stdout, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
