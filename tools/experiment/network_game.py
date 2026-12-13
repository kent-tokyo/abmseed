"""Synchronous pairwise evolutionary games on undirected network snapshots."""
import math
import random
from . import network_snapshot


def run(snapshot, strategies, matrix, steps, seed, beta=1.0, mutation=0.0):
    """Play each edge once per step, then imitate a uniformly chosen neighbor.

    Matrix is indexed by own and neighbor strategy. Fermi imitation uses the
    difference in total payoffs. Isolates retain their strategy except mutation.
    Returns the initial state and each subsequent state with their payoffs.
    """
    graph = network_snapshot.inspect(snapshot)
    if graph['directed']:
        raise ValueError('only undirected graphs are supported')
    removed = set(graph['removed'])
    nodes = [i for i in range(graph['slots']) if i not in removed]
    if not isinstance(strategies, dict) or set(strategies) != set(nodes):
        raise ValueError('strategies must cover all live node IDs')
    if any(type(v) is not int or v not in (0, 1) for v in strategies.values()):
        raise ValueError('strategies must be 0 or 1')
    if not isinstance(matrix, (tuple, list)) or len(matrix) != 2 or any(not isinstance(r, (tuple, list)) or len(r) != 2 for r in matrix):
        raise ValueError('matrix must be 2 by 2')
    if any(type(x) not in (int, float) or not math.isfinite(x) or abs(x) > 1e100 for row in matrix for x in row):
        raise ValueError('payoffs must be finite and bounded')
    if type(steps) is not int or not 0 <= steps <= 100000 or type(seed) is not int:
        raise ValueError('invalid steps or seed')
    if type(beta) not in (int, float) or not math.isfinite(beta) or not 0 <= beta <= 1e100:
        raise ValueError('invalid selection strength')
    if type(mutation) not in (int, float) or not math.isfinite(mutation) or not 0 <= mutation <= 1:
        raise ValueError('invalid mutation probability')
    neighbors = {i: [] for i in nodes}
    for a, b in graph['edges']:
        neighbors[a].append(b)
        neighbors[b].append(a)
    rng = random.Random(seed)
    state = dict(strategies)
    history = []
    for tick in range(steps + 1):
        payoff = {i: sum(matrix[state[i]][state[j]] for j in neighbors[i]) for i in nodes}
        history.append({'tick': tick, 'strategies': dict(state), 'payoffs': payoff})
        if tick == steps:
            break
        updated = {}
        for i in nodes:
            value = state[i]
            if neighbors[i]:
                j = rng.choice(neighbors[i])
                delta = beta * (payoff[j] - payoff[i])
                probability = 1 / (1 + math.exp(-delta)) if delta >= 0 else math.exp(delta) / (1 + math.exp(delta))
                if rng.random() < probability:
                    value = state[j]
            if rng.random() < mutation:
                value = 1 - value
            updated[i] = value
        state = updated
    return history
