"""Bounded directed graph topologies as reproducible network snapshots."""
import math
import random
from . import network_snapshot

MAX_NODES = 10_000
MAX_EDGES = 250_000
MAX_CANDIDATES = 1_000_000


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer in [{low}, {high}]')
    return value


def _budget(nodes, edges):
    if nodes > MAX_NODES or edges > MAX_EDGES:
        raise ValueError('graph exceeds node or edge limit')


def _snapshot(nodes, edges):
    return network_snapshot.create(True, nodes, [], [list(edge) for edge in sorted(edges)])


def _path(n, both):
    _integer(n, 'n', 0, MAX_NODES)
    _budget(n, max(0, n-1) * (2 if both else 1))
    edges = [(i, i+1) for i in range(n-1)]
    if both: edges += [(b, a) for a, b in edges]
    return _snapshot(n, edges)


def path(n):
    """Arcs from each node to the next."""
    return _path(n, False)


def bidirectional_path(n):
    return _path(n, True)


def _cycle(n, both):
    _integer(n, 'n', 3 if both else 2, MAX_NODES)
    _budget(n, n * (2 if both else 1))
    edges = [(i, (i+1) % n) for i in range(n)]
    if both: edges += [(b, a) for a, b in edges]
    return _snapshot(n, edges)


def cycle(n):
    return _cycle(n, False)


def bidirectional_cycle(n):
    return _cycle(n, True)


def _star(leaves, direction):
    _integer(leaves, 'leaves', 0, MAX_NODES-1)
    _budget(leaves+1, leaves * (2 if direction == 'both' else 1))
    out = [(0, i) for i in range(1, leaves+1)]
    edges = out if direction == 'out' else [(b, a) for a, b in out]
    if direction == 'both': edges = out + edges
    return _snapshot(leaves+1, edges)


def out_star(leaves):
    return _star(leaves, 'out')


def in_star(leaves):
    return _star(leaves, 'in')


def bidirectional_star(leaves):
    return _star(leaves, 'both')


def complete(n):
    _integer(n, 'n', 0, MAX_NODES)
    _budget(n, n*(n-1))
    return _snapshot(n, ((i, j) for i in range(n) for j in range(n) if i != j))


def transitive_tournament(n):
    _integer(n, 'n', 0, MAX_NODES)
    _budget(n, n*(n-1)//2)
    return _snapshot(n, ((i, j) for i in range(n) for j in range(i+1, n)))


def _bipartite(left, right, direction):
    _integer(left, 'left', 0, MAX_NODES)
    _integer(right, 'right', 0, MAX_NODES)
    _budget(left+right, left*right*(2 if direction == 'both' else 1))
    out = [(i, left+j) for i in range(left) for j in range(right)]
    edges = out if direction == 'out' else [(b, a) for a, b in out]
    if direction == 'both': edges = out + edges
    return _snapshot(left+right, edges)


def out_bipartite(left, right):
    return _bipartite(left, right, 'out')


def in_bipartite(left, right):
    return _bipartite(left, right, 'in')


def bidirectional_bipartite(left, right):
    return _bipartite(left, right, 'both')


def _tree(branching, height, direction):
    _integer(branching, 'branching', 1, MAX_NODES)
    _integer(height, 'height', 0, MAX_NODES)
    n, width = 1, 1
    for _ in range(height):
        width *= branching
        n += width
        _budget(n, (n-1)*(2 if direction == 'both' else 1))
    out = [((i-1)//branching, i) for i in range(1, n)]
    edges = out if direction == 'out' else [(b, a) for a, b in out]
    if direction == 'both': edges = out + edges
    return _snapshot(n, edges)


def out_tree(branching, height):
    return _tree(branching, height, 'out')


def in_tree(branching, height):
    return _tree(branching, height, 'in')


def bidirectional_tree(branching, height):
    return _tree(branching, height, 'both')


def grid(rows, columns):
    _integer(rows, 'rows', 1, MAX_NODES)
    _integer(columns, 'columns', 1, MAX_NODES)
    n = rows*columns
    _budget(n, rows*(columns-1)+(rows-1)*columns)
    edges = []
    for row in range(rows):
        for col in range(columns):
            node = row*columns+col
            if col+1 < columns: edges.append((node, node+1))
            if row+1 < rows: edges.append((node, node+columns))
    return _snapshot(n, edges)


def toroidal_grid(rows, columns):
    _integer(rows, 'rows', 2, MAX_NODES)
    _integer(columns, 'columns', 2, MAX_NODES)
    n = rows*columns
    _budget(n, 2*n)
    edges = [(r*columns+c, r*columns+(c+1)%columns) for r in range(rows) for c in range(columns)]
    edges += [(r*columns+c, ((r+1)%rows)*columns+c) for r in range(rows) for c in range(columns)]
    return _snapshot(n, edges)


def circulant(n, offsets):
    _integer(n, 'n', 1, MAX_NODES)
    if not isinstance(offsets, (list, tuple)) or any(type(i) is not int or not 1 <= i < n for i in offsets) or len(set(offsets)) != len(offsets):
        raise ValueError('offsets must be distinct integers from 1 to n-1')
    _budget(n, n*len(offsets))
    return _snapshot(n, ((i, (i+offset)%n) for i in range(n) for offset in offsets))


def _probability(value):
    if type(value) not in (int, float): raise ValueError('probability must be between 0 and 1')
    try: valid = math.isfinite(value) and 0 <= value <= 1
    except OverflowError: valid = False
    if not valid: raise ValueError('probability must be between 0 and 1')
    return value


def _random_graph(n, probability, seed, dag):
    _integer(n, 'n', 0, MAX_NODES)
    _integer(seed, 'seed', 0, 2**64-1)
    probability = _probability(probability)
    candidates = n*(n-1)//(2 if dag else 1)
    if candidates > MAX_CANDIDATES: raise ValueError('candidate pair budget exceeded')
    if probability == 1: _budget(n, candidates)
    rng = random.Random(seed)
    edges = []
    for i in range(n):
        for j in range(i+1 if dag else 0, n):
            if i != j and rng.random() < probability:
                edges.append((i, j))
                if len(edges) > MAX_EDGES: raise ValueError('graph exceeds edge limit')
    return _snapshot(n, edges)


def erdos_renyi(n, probability, seed):
    """Each ordered node pair is sampled independently."""
    return _random_graph(n, probability, seed, False)


def random_dag(n, probability, seed):
    """Each increasing-ID pair is sampled independently, making a DAG."""
    return _random_graph(n, probability, seed, True)
