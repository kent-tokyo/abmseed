"""Additional deterministic metrics for unweighted network snapshots.

Algorithms run in Python and target small to moderate graphs. Undefined
metrics are None; node identifiers always refer to the original snapshot.
"""
from collections import Counter, deque
import json
import math
import statistics
import sys

from . import network_analysis as na
from .digest import load_json


def _distances(adjacency):
    return {node: na._bfs(adjacency, node)[0] for node in adjacency}


def eccentricities(snapshot):
    _, out, _ = na._read(snapshot)
    distances = _distances(out)
    return [{'node': n, 'eccentricity': max(d.values()) if len(d) == len(out) else None}
            for n, d in distances.items()]


def _extreme(snapshot, maximum):
    rows = eccentricities(snapshot)
    if not rows or any(row['eccentricity'] is None for row in rows):
        return None
    return (max if maximum else min)(row['eccentricity'] for row in rows)


def radius(snapshot):
    return _extreme(snapshot, False)


def diameter(snapshot):
    return _extreme(snapshot, True)


def center(snapshot):
    rows = eccentricities(snapshot)
    if not rows or any(row['eccentricity'] is None for row in rows):
        return None
    target = min(row['eccentricity'] for row in rows)
    return [row['node'] for row in rows if row['eccentricity'] == target]


def periphery(snapshot):
    rows = eccentricities(snapshot)
    if not rows or any(row['eccentricity'] is None for row in rows):
        return None
    target = max(row['eccentricity'] for row in rows)
    return [row['node'] for row in rows if row['eccentricity'] == target]


def average_shortest_path(snapshot):
    _, out, _ = na._read(snapshot)
    n = len(out)
    if n < 2:
        return None
    distances = _distances(out)
    if any(len(row) != n for row in distances.values()):
        return None
    return sum(sum(row.values()) for row in distances.values()) / (n * (n - 1))


def global_efficiency(snapshot):
    _, out, _ = na._read(snapshot)
    n = len(out)
    if n < 2:
        return None
    return math.fsum(1 / d for distances in _distances(out).values() for d in distances.values() if d) / (n * (n - 1))


def closeness(snapshot, direction='out'):
    _, out, inc = na._read(snapshot)
    if direction not in ('out', 'in'):
        raise ValueError('direction must be out or in')
    adjacency = out if direction == 'out' else inc
    n = len(adjacency)
    result = []
    for node, distances in _distances(adjacency).items():
        reachable = len(distances) - 1
        value = (reachable * reachable / ((n - 1) * sum(distances.values()))) if reachable and n > 1 else 0.0
        result.append({'node': node, 'centrality': value})
    return result


def harmonic_closeness(snapshot, direction='out'):
    _, out, inc = na._read(snapshot)
    if direction not in ('out', 'in'):
        raise ValueError('direction must be out or in')
    adjacency = out if direction == 'out' else inc
    n = len(adjacency)
    return [{'node': node, 'centrality': math.fsum(1 / d for d in distances.values() if d) / (n - 1) if n > 1 else 0.0}
            for node, distances in _distances(adjacency).items()]


def _brandes(snapshot):
    value, out, _ = na._read(snapshot)
    vertices = {n: 0.0 for n in out}
    edges = {(a, b): 0.0 for a, b in map(tuple, value['edges'])}
    for source in out:
        stack, predecessors = [], {n: [] for n in out}
        paths, distance = {n: 0 for n in out}, {source: 0}
        paths[source] = 1
        queue = deque([source])
        while queue:
            node = queue.popleft()
            stack.append(node)
            for neighbor in sorted(out[node]):
                if neighbor not in distance:
                    distance[neighbor] = distance[node] + 1
                    queue.append(neighbor)
                if distance[neighbor] == distance[node] + 1:
                    paths[neighbor] += paths[node]
                    predecessors[neighbor].append(node)
        dependency = {n: 0.0 for n in out}
        while stack:
            target = stack.pop()
            for predecessor in predecessors[target]:
                contribution = (paths[predecessor] / paths[target]) * (1.0 + dependency[target])
                key = (predecessor, target) if value['directed'] else tuple(sorted((predecessor, target)))
                edges[key] += contribution
                dependency[predecessor] += contribution
            if target != source:
                vertices[target] += dependency[target]
    scale = 1.0 if value['directed'] else 0.5
    return ({node: score * scale for node, score in vertices.items()},
            {edge: score * scale for edge, score in edges.items()})


def betweenness(snapshot):
    vertices, _ = _brandes(snapshot)
    return [{'node': n, 'centrality': score} for n, score in vertices.items()]


def edge_betweenness(snapshot):
    _, edges = _brandes(snapshot)
    return [{'source': a, 'target': b, 'centrality': score} for (a, b), score in edges.items()]


def degree_centrality(snapshot, direction='out'):
    _, out, inc = na._read(snapshot)
    if direction not in ('out', 'in'):
        raise ValueError('direction must be out or in')
    adjacency = out if direction == 'out' else inc
    n = len(adjacency)
    return [{'node': node, 'centrality': len(neighbors) / (n - 1) if n > 1 else 0.0}
            for node, neighbors in adjacency.items()]


def degree_histogram(snapshot, direction='out'):
    _, out, inc = na._read(snapshot)
    if direction not in ('out', 'in'):
        raise ValueError('direction must be out or in')
    adjacency = out if direction == 'out' else inc
    counts = Counter(len(neighbors) for neighbors in adjacency.values())
    return [{'degree': degree, 'count': counts[degree]} for degree in sorted(counts)]


def degree_assortativity(snapshot):
    value, out, _ = na._read(snapshot)
    na._undirected(value)
    pairs = [(len(out[a]), len(out[b])) for a, b in value['edges']]
    if not pairs:
        return None
    # Both orientations are used to make the coefficient independent of IDs.
    x = [a for a, b in pairs] + [b for a, b in pairs]
    y = [b for a, b in pairs] + [a for a, b in pairs]
    if min(x) == max(x):
        return None
    return max(-1.0, min(1.0, statistics.correlation(x, y)))


def transitivity(snapshot):
    value, out, _ = na._read(snapshot)
    na._undirected(value)
    triples = sum(len(neighbors) * (len(neighbors) - 1) // 2 for neighbors in out.values())
    if not triples:
        return None
    return sum(na._triangles(out).values()) / triples


def _partition(out, groups):
    if type(groups) is not list or not groups:
        raise ValueError('partition must contain nonempty groups')
    seen = set()
    for group in groups:
        if type(group) is not list or not group:
            raise ValueError('partition groups must be nonempty arrays')
        for node in group:
            na._node(node, out)
            if node in seen:
                raise ValueError('partition nodes must be unique')
            seen.add(node)
    if seen != set(out):
        raise ValueError('partition must cover all live nodes')
    return [set(group) for group in groups]


def _subset(out, nodes):
    if type(nodes) is not list or not nodes:
        raise ValueError('subset must be a nonempty array')
    for node in nodes:
        na._node(node, out)
    group = set(nodes)
    if len(group) != len(nodes) or len(group) == len(out):
        raise ValueError('subset must contain distinct nodes and leave a complement')
    return group


def cut_size(snapshot, nodes):
    value, out, _ = na._read(snapshot)
    na._undirected(value)
    group = _subset(out, nodes)
    return sum(1 for a, b in value['edges'] if (a in group) != (b in group))


def conductance(snapshot, nodes):
    value, out, _ = na._read(snapshot)
    na._undirected(value)
    group = _subset(out, nodes)
    cut = sum(1 for a, b in value['edges'] if (a in group) != (b in group))
    volume = sum(len(out[n]) for n in group)
    complement_volume = sum(len(out[n]) for n in out if n not in group)
    denominator = min(volume, complement_volume)
    return cut / denominator if denominator else None


def modularity(snapshot, groups):
    value, out, _ = na._read(snapshot)
    na._undirected(value)
    partition = _partition(out, groups)
    m = len(value['edges'])
    if not m:
        return None
    return math.fsum(sum(1 for a, b in value['edges'] if a in group and b in group) / m -
                     (sum(len(out[n]) for n in group) / (2 * m)) ** 2 for group in partition)


def _pair(snapshot, a, b):
    value, out, _ = na._read(snapshot)
    na._undirected(value)
    na._node(a, out)
    na._node(b, out)
    if a == b:
        raise ValueError('node pair must be distinct')
    return out, out[a] & out[b], out[a] | out[b]


def common_neighbors(snapshot, a, b):
    _, common, _ = _pair(snapshot, a, b)
    return sorted(common)


def jaccard(snapshot, a, b):
    _, common, union = _pair(snapshot, a, b)
    return len(common) / len(union) if union else None


def adamic_adar(snapshot, a, b):
    out, common, _ = _pair(snapshot, a, b)
    return math.fsum(1 / math.log(len(out[n])) for n in sorted(common))


def resource_allocation(snapshot, a, b):
    out, common, _ = _pair(snapshot, a, b)
    return math.fsum(1 / len(out[n]) for n in sorted(common))


def preferential_attachment(snapshot, a, b):
    out, _, _ = _pair(snapshot, a, b)
    return len(out[a]) * len(out[b])


def main():
    operations = {name.replace('_', '-'): globals()[name] for name in (
        'eccentricities', 'radius', 'diameter', 'center', 'periphery', 'average_shortest_path',
        'global_efficiency', 'closeness', 'harmonic_closeness', 'betweenness', 'edge_betweenness',
        'degree_centrality', 'degree_histogram', 'degree_assortativity', 'transitivity', 'cut_size',
        'conductance', 'modularity', 'common_neighbors', 'jaccard', 'adamic_adar',
        'resource_allocation', 'preferential_attachment')}
    if len(sys.argv) != 2 or sys.argv[1] not in operations:
        raise SystemExit('usage: python -m tools.experiment.network_metrics OPERATION < request.json')
    request = load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    json.dump(operations[sys.argv[1]](**request), sys.stdout, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
