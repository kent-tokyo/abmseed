"""Bounded undirected network generators returning abmseed snapshots.

Random generators use Python's random.Random; record the Python runtime and
seed to reproduce them. Node IDs are zero-based and are never renumbered.
"""
import math
import random
import re

from . import network_snapshot as ns

_MAX_NODES = 5000
_MAX_EDGES = 100_000
_MAX_PAIRS = 500_000
_U64 = 2**64 - 1


def _int(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'invalid {name}')
    return value


def _number(value, low, high, name):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {name}')
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f'invalid {name}') from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f'invalid {name}')
    return number


def _rng(seed):
    if type(seed) is int:
        value = _int(seed, 0, _U64, 'seed')
    elif isinstance(seed, str) and re.fullmatch(r'0|[1-9][0-9]{0,19}', seed):
        value = _int(int(seed), 0, _U64, 'seed')
    else:
        raise ValueError('invalid seed')
    return random.Random(value)


class _Builder:
    def __init__(self, nodes):
        self.n = _int(nodes, 0, _MAX_NODES, 'node count')
        self.edges = set()

    def add(self, u, v):
        if u == v:
            return
        edge = (min(u, v), max(u, v))
        if edge not in self.edges and len(self.edges) >= _MAX_EDGES:
            raise ValueError('edge budget exceeded')
        self.edges.add(edge)

    def clique(self, vertices):
        for i, u in enumerate(vertices):
            for v in vertices[i + 1:]:
                self.add(u, v)

    def snapshot(self):
        return ns.create(False, self.n, [], [list(e) for e in sorted(self.edges)])


def _clique_budget(size, times=1):
    if times * size * (size - 1) // 2 > _MAX_EDGES:
        raise ValueError('edge budget exceeded')


def path(n):
    g = _Builder(n)
    for i in range(n - 1): g.add(i, i + 1)
    return g.snapshot()


def cycle(n):
    _int(n, 3, _MAX_NODES, 'node count')
    g = _Builder(n)
    for i in range(n): g.add(i, (i + 1) % n)
    return g.snapshot()


def star(leaves):
    _int(leaves, 0, _MAX_NODES - 1, 'leaves')
    g = _Builder(leaves + 1)
    for i in range(1, leaves + 1): g.add(0, i)
    return g.snapshot()


def complete(n):
    _int(n, 0, _MAX_NODES, 'node count')
    _clique_budget(n)
    g = _Builder(n)
    g.clique(list(range(n)))
    return g.snapshot()


def complete_bipartite(left, right):
    _int(left, 0, _MAX_NODES, 'left')
    _int(right, 0, _MAX_NODES, 'right')
    if left * right > _MAX_EDGES:
        raise ValueError('edge budget exceeded')
    g = _Builder(left + right)
    for i in range(left):
        for j in range(left, left + right): g.add(i, j)
    return g.snapshot()


def wheel(n):
    _int(n, 4, _MAX_NODES, 'node count')
    g = _Builder(n)
    for i in range(1, n):
        g.add(0, i)
        g.add(i, 1 + i % (n - 1))
    return g.snapshot()


def ladder(rungs):
    _int(rungs, 2, _MAX_NODES // 2, 'rungs')
    g = _Builder(2 * rungs)
    for i in range(rungs):
        g.add(i, i + rungs)
        if i + 1 < rungs:
            g.add(i, i + 1)
            g.add(i + rungs, i + rungs + 1)
    return g.snapshot()


def circular_ladder(rungs):
    _int(rungs, 3, _MAX_NODES // 2, 'rungs')
    g = _Builder(2 * rungs)
    for i in range(rungs):
        g.add(i, i + rungs)
        g.add(i, (i + 1) % rungs)
        g.add(i + rungs, (i + 1) % rungs + rungs)
    return g.snapshot()


def _grid(width, height, diagonal, periodic):
    _int(width, 1, _MAX_NODES, 'width')
    _int(height, 1, _MAX_NODES, 'height')
    if type(periodic) is not bool:
        raise ValueError('periodic must be boolean')
    g = _Builder(width * height)
    offsets = [(1, 0), (0, 1)] + ([(1, 1), (1, -1)] if diagonal else [])
    for y in range(height):
        for x in range(width):
            for dx, dy in offsets:
                nx, ny = x + dx, y + dy
                if periodic:
                    nx, ny = nx % width, ny % height
                if 0 <= nx < width and 0 <= ny < height:
                    g.add(y * width + x, ny * width + nx)
    return g.snapshot()


def grid(width, height, *, periodic=False):
    """Four-neighbor rectangular grid, optionally wrapped on both axes."""
    return _grid(width, height, False, periodic)


def king_grid(width, height, *, periodic=False):
    """Eight-neighbor rectangular grid, optionally wrapped on both axes."""
    return _grid(width, height, True, periodic)


def balanced_tree(branching, height):
    _int(branching, 1, _MAX_NODES, 'branching')
    _int(height, 0, _MAX_NODES - 1, 'height')
    total, level = 1, 1
    for _ in range(height):
        level *= branching
        total += level
        if total > _MAX_NODES:
            raise ValueError('node budget exceeded')
    g = _Builder(total)
    for child in range(1, total): g.add((child - 1) // branching, child)
    return g.snapshot()


def hypercube(dimension):
    _int(dimension, 0, 12, 'dimension')
    n = 2**dimension
    g = _Builder(n)
    for node in range(n):
        for bit in range(dimension): g.add(node, node ^ (1 << bit))
    return g.snapshot()


def lollipop(clique_size, tail_length):
    _int(clique_size, 2, _MAX_NODES, 'clique size')
    _int(tail_length, 1, _MAX_NODES, 'tail length')
    _clique_budget(clique_size)
    g = _Builder(clique_size + tail_length)
    g.clique(list(range(clique_size)))
    for i in range(clique_size - 1, clique_size + tail_length - 1): g.add(i, i + 1)
    return g.snapshot()


def barbell(clique_size, bridge_length):
    _int(clique_size, 2, _MAX_NODES, 'clique size')
    _int(bridge_length, 0, _MAX_NODES, 'bridge length')
    _clique_budget(clique_size, 2)
    g = _Builder(2 * clique_size + bridge_length)
    g.clique(list(range(clique_size)))
    start = clique_size + bridge_length
    g.clique(list(range(start, start + clique_size)))
    for i in range(clique_size - 1, start): g.add(i, i + 1)
    return g.snapshot()


def windmill(cliques, clique_size):
    _int(cliques, 1, _MAX_NODES, 'cliques')
    _int(clique_size, 2, _MAX_NODES, 'clique size')
    _clique_budget(clique_size, cliques)
    g = _Builder(1 + cliques * (clique_size - 1))
    for i in range(cliques):
        start = 1 + i * (clique_size - 1)
        g.clique([0] + list(range(start, start + clique_size - 1)))
    return g.snapshot()


def ring_of_cliques(cliques, clique_size):
    _int(cliques, 3, _MAX_NODES, 'cliques')
    _int(clique_size, 2, _MAX_NODES, 'clique size')
    _clique_budget(clique_size, cliques)
    g = _Builder(cliques * clique_size)
    for i in range(cliques):
        g.clique(list(range(i * clique_size, (i + 1) * clique_size)))
        g.add(i * clique_size, ((i + 1) % cliques) * clique_size)
    return g.snapshot()


def circulant(n, offsets):
    _int(n, 1, _MAX_NODES, 'node count')
    if not isinstance(offsets, list) or len(offsets) > n - 1 or any(type(d) is not int or not 1 <= d < n for d in offsets) or len(set(offsets)) != len(offsets):
        raise ValueError('offsets must be distinct integers between 1 and n-1')
    if n * len(offsets) > 2 * _MAX_EDGES:
        raise ValueError('edge work budget exceeded')
    g = _Builder(n)
    for i in range(n):
        for distance in offsets: g.add(i, (i + distance) % n)
    return g.snapshot()


def _pairs(n):
    _int(n, 0, _MAX_NODES, 'node count')
    count = n * (n - 1) // 2
    if count > _MAX_PAIRS:
        raise ValueError('candidate pair budget exceeded')
    return count


def erdos_renyi(n, probability, seed):
    _pairs(n)
    p, rng = _number(probability, 0, 1, 'probability'), _rng(seed)
    g = _Builder(n)
    for i in range(n):
        for j in range(i + 1, n):
            if rng.random() < p: g.add(i, j)
    return g.snapshot()


def gnm_random(n, edges, seed):
    pairs = _pairs(n)
    _int(edges, 0, min(pairs, _MAX_EDGES), 'edge count')
    rng = _rng(seed)
    selected = set(rng.sample(range(pairs), edges))
    g = _Builder(n)
    index = 0
    for i in range(n):
        for j in range(i + 1, n):
            if index in selected: g.add(i, j)
            index += 1
    return g.snapshot()


def watts_strogatz(n, degree, probability, seed):
    _int(n, 3, _MAX_NODES, 'node count')
    _int(degree, 2, n - 1, 'degree')
    if degree % 2:
        raise ValueError('degree must be even')
    if n * degree // 2 > _MAX_EDGES or n * n > _MAX_PAIRS:
        raise ValueError('edge or rewiring work budget exceeded')
    p, rng = _number(probability, 0, 1, 'probability'), _rng(seed)
    adj = [set() for _ in range(n)]
    for d in range(1, degree // 2 + 1):
        for i in range(n):
            j = (i + d) % n
            adj[i].add(j); adj[j].add(i)
    for d in range(1, degree // 2 + 1):
        for i in range(n):
            j = (i + d) % n
            if rng.random() < p:
                candidates = [v for v in range(n) if v != i and v not in adj[i]]
                if candidates:
                    target = rng.choice(candidates)
                    adj[i].remove(j); adj[j].remove(i)
                    adj[i].add(target); adj[target].add(i)
    g = _Builder(n)
    for i, targets in enumerate(adj):
        for j in targets:
            if i < j: g.add(i, j)
    return g.snapshot()


def random_geometric(n, radius, seed):
    _pairs(n)
    r, rng = _number(radius, 0, 2, 'radius'), _rng(seed)
    coordinates = [[rng.random(), rng.random()] for _ in range(n)]
    g = _Builder(n)
    for i in range(n):
        for j in range(i + 1, n):
            if math.dist(coordinates[i], coordinates[j]) <= r: g.add(i, j)
    return {'snapshot': g.snapshot(), 'coordinates': coordinates}
