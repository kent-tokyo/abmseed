"""Bounded interventions on undirected topology snapshots, preserving node IDs."""
from collections import deque
import json
import platform
import random
import sys

import abmseed
from . import network_snapshot as ns
from .digest import canonical, load_json, verify, wrap

MAX_SLOTS = 5000
MAX_EDGES = 100_000
MAX_WORK = 1_000_000


def _read(snapshot):
    value = ns.inspect(snapshot)
    if value['directed']:
        raise ValueError('intervention requires an undirected graph')
    if value['slots'] > MAX_SLOTS or len(value['edges']) > MAX_EDGES:
        raise ValueError('snapshot exceeds intervention limits')
    removed = set(value['removed'])
    neighbors = {i: set() for i in range(value['slots']) if i not in removed}
    edges = set(map(tuple, value['edges']))
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    return value, neighbors, edges


def _save(value, nodes, edges):
    if len(edges) > MAX_EDGES:
        raise ValueError('result exceeds edge limit')
    removed = sorted(set(range(value['slots'])) - set(nodes))
    return ns.create(False, value['slots'], removed, [list(edge) for edge in sorted(edges)])


def _count(value, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError('count exceeds available items')
    return value


def _seed(seed):
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('seed must fit u64')
    return seed


def _sample(items, count, seed):
    """Sample the sorted population using the intervention's validated seed."""
    return set(random.Random(_seed(seed)).sample(sorted(items), _count(count, len(items))))


def _ranked_nodes(neighbors, count, *, descending):
    """Rank by degree and resolve ties by ascending node ID."""
    return set(sorted(neighbors, key=lambda node: (
        -len(neighbors[node]) if descending else len(neighbors[node]), node
    ))[:_count(count, len(neighbors))])


def _without_incident_edges(edges, nodes):
    return {(a, b) for a, b in edges if a not in nodes and b not in nodes}


def _nodes(nodes, neighbors, allow_empty=True):
    if type(nodes) is not list or (not nodes and not allow_empty):
        raise ValueError('nodes must be an array')
    if any(type(node) is not int or node not in neighbors for node in nodes) or len(nodes) != len(set(nodes)):
        raise ValueError('nodes must be distinct live IDs')
    return set(nodes)


def _selected(value, neighbors, edges, removed):
    keep = set(neighbors) - removed
    return _save(value, keep, {(a, b) for a, b in edges if a in keep and b in keep})


def remove_nodes(snapshot, nodes):
    value, neighbors, edges = _read(snapshot)
    return _selected(value, neighbors, edges, _nodes(nodes, neighbors))


def isolate_nodes(snapshot, nodes):
    value, neighbors, edges = _read(snapshot)
    selected = _nodes(nodes, neighbors)
    return _save(value, neighbors, _without_incident_edges(edges, selected))


def remove_random_nodes(snapshot, count, seed):
    value, neighbors, edges = _read(snapshot)
    chosen = _sample(neighbors, count, seed)
    return _selected(value, neighbors, edges, chosen)


def sample_nodes(snapshot, count, seed):
    value, neighbors, edges = _read(snapshot)
    chosen = _sample(neighbors, count, seed)
    return _selected(value, neighbors, edges, set(neighbors) - chosen)


def remove_high_degree(snapshot, count):
    value, neighbors, edges = _read(snapshot)
    chosen = _ranked_nodes(neighbors, count, descending=True)
    return _selected(value, neighbors, edges, chosen)


def remove_low_degree(snapshot, count):
    value, neighbors, edges = _read(snapshot)
    chosen = _ranked_nodes(neighbors, count, descending=False)
    return _selected(value, neighbors, edges, chosen)


def isolate_high_degree(snapshot, count):
    value, neighbors, edges = _read(snapshot)
    chosen = _ranked_nodes(neighbors, count, descending=True)
    return _save(value, neighbors, _without_incident_edges(edges, chosen))


def remove_adaptive_high_degree(snapshot, count):
    value, neighbors, edges = _read(snapshot)
    _count(count, len(neighbors))
    if count * (len(neighbors) + len(edges)) > MAX_WORK:
        raise ValueError('adaptive removal exceeds work limit')
    removed = set()
    for _ in range(count):
        node = min(neighbors, key=lambda n: (-len(neighbors[n]), n))
        for neighbor in neighbors[node]:
            neighbors[neighbor].remove(node)
        del neighbors[node]
        removed.add(node)
    return _selected(value, {**neighbors, **{n: set() for n in removed}}, edges, removed)


def remove_below_degree(snapshot, minimum):
    value, neighbors, edges = _read(snapshot)
    _count(minimum, MAX_SLOTS)
    return _selected(value, neighbors, edges, {n for n in neighbors if len(neighbors[n]) < minimum})


def remove_above_degree(snapshot, maximum):
    value, neighbors, edges = _read(snapshot)
    _count(maximum, MAX_SLOTS)
    return _selected(value, neighbors, edges, {n for n in neighbors if len(neighbors[n]) > maximum})


def remove_isolates(snapshot):
    return remove_below_degree(snapshot, 1)


def _components(neighbors):
    remaining = set(neighbors)
    result = []
    while remaining:
        root = min(remaining)
        remaining.remove(root)
        queue = [root]
        group = {root}
        while queue:
            for node in sorted(neighbors[queue.pop()] & remaining):
                remaining.remove(node)
                group.add(node)
                queue.append(node)
        result.append(group)
    return result


def largest_component(snapshot):
    value, neighbors, edges = _read(snapshot)
    components = _components(neighbors)
    if not components:
        return _save(value, [], set())
    keep = min(components, key=lambda c: (-len(c), min(c)))
    return _selected(value, neighbors, edges, set(neighbors) - keep)


def ego_network(snapshot, node, hops):
    value, neighbors, edges = _read(snapshot)
    _nodes([node], neighbors)
    _count(hops, MAX_SLOTS)
    seen, queue = {node}, deque([(node, 0)])
    while queue:
        current, distance = queue.popleft()
        if distance == hops:
            continue
        for target in sorted(neighbors[current] - seen):
            seen.add(target)
            queue.append((target, distance + 1))
    return _selected(value, neighbors, edges, set(neighbors) - seen)


def remove_random_edges(snapshot, count, seed):
    value, neighbors, edges = _read(snapshot)
    chosen = _sample(edges, count, seed)
    return _save(value, neighbors, edges - chosen)


def sample_edges(snapshot, count, seed):
    value, neighbors, edges = _read(snapshot)
    chosen = _sample(edges, count, seed)
    return _save(value, neighbors, chosen)


def remove_incident_edges(snapshot, nodes):
    return isolate_nodes(snapshot, nodes)


def remove_between_groups(snapshot, group_a, group_b):
    value, neighbors, edges = _read(snapshot)
    a, b = _nodes(group_a, neighbors), _nodes(group_b, neighbors)
    if a & b:
        raise ValueError('groups must be disjoint')
    return _save(value, neighbors, {(x, y) for x, y in edges if not ((x in a and y in b) or (x in b and y in a))})


def remove_within_group(snapshot, nodes):
    value, neighbors, edges = _read(snapshot)
    group = _nodes(nodes, neighbors)
    return _save(value, neighbors, {(a, b) for a, b in edges if not (a in group and b in group)})


def add_clique(snapshot, nodes):
    value, neighbors, edges = _read(snapshot)
    group = sorted(_nodes(nodes, neighbors))
    if len(group) * (len(group) - 1) // 2 > MAX_WORK:
        raise ValueError('clique exceeds work limit')
    edges.update((a, b) for i, a in enumerate(group) for b in group[i + 1:])
    return _save(value, neighbors, edges)


def add_between_groups(snapshot, group_a, group_b):
    value, neighbors, edges = _read(snapshot)
    a, b = _nodes(group_a, neighbors), _nodes(group_b, neighbors)
    if a & b:
        raise ValueError('groups must be disjoint')
    if len(a) * len(b) > MAX_WORK:
        raise ValueError('edge additions exceed work limit')
    edges.update((min(x, y), max(x, y)) for x in a for y in b)
    return _save(value, neighbors, edges)


def connect_components(snapshot):
    value, neighbors, edges = _read(snapshot)
    roots = [min(c) for c in _components(neighbors)]
    edges.update((a, b) for a, b in zip(roots, roots[1:]))
    return _save(value, neighbors, edges)


def add_random_edges(snapshot, count, seed):
    value, neighbors, edges = _read(snapshot)
    ids = sorted(neighbors)
    possible = len(ids) * (len(ids) - 1) // 2
    if possible > MAX_WORK:
        raise ValueError('candidate pairs exceed work limit')
    missing = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:] if (a, b) not in edges]
    chosen = random.Random(_seed(seed)).sample(missing, _count(count, len(missing)))
    return _save(value, neighbors, edges | set(chosen))


def close_triangles(snapshot, count, seed):
    value, neighbors, edges = _read(snapshot)
    if sum(len(row) ** 2 for row in neighbors.values()) > MAX_WORK:
        raise ValueError('triangle candidates exceed work limit')
    candidates = set()
    for row in neighbors.values():
        ids = sorted(row)
        candidates.update((a, b) for i, a in enumerate(ids) for b in ids[i + 1:] if (a, b) not in edges)
    chosen = random.Random(_seed(seed)).sample(sorted(candidates), _count(count, len(candidates)))
    return _save(value, neighbors, edges | set(chosen))


_NAMES = ('remove_nodes', 'isolate_nodes', 'remove_random_nodes', 'sample_nodes', 'remove_high_degree',
          'remove_low_degree', 'isolate_high_degree', 'remove_adaptive_high_degree', 'remove_below_degree',
          'remove_above_degree', 'remove_isolates', 'largest_component', 'ego_network', 'remove_random_edges',
          'sample_edges', 'remove_incident_edges', 'remove_between_groups', 'remove_within_group', 'add_clique',
          'add_between_groups', 'connect_components', 'add_random_edges', 'close_triangles')
_OPERATIONS = {name: globals()[name] for name in _NAMES}


def apply(snapshot, name, parameters):
    if type(name) is not str or name not in _OPERATIONS or type(parameters) is not dict:
        raise ValueError('invalid intervention request')
    return _OPERATIONS[name](snapshot, **parameters)


def record(snapshot, name, parameters):
    result = apply(snapshot, name, parameters)
    return wrap({'format_version': 1, 'kind': 'network-intervention', 'engine_version': abmseed.__version__,
                 'python_implementation': platform.python_implementation(), 'python_version': platform.python_version(),
                 'source': snapshot, 'name': name, 'parameters': parameters, 'result': result})


def inspect_record(envelope):
    value = verify(envelope)
    if type(value) is not dict or set(value) != {'format_version', 'kind', 'engine_version', 'python_implementation',
                                                  'python_version', 'source', 'name', 'parameters', 'result'}:
        raise ValueError('invalid intervention record')
    if type(value['format_version']) is not int or value['format_version'] != 1 or value['kind'] != 'network-intervention':
        raise ValueError('unsupported intervention record')
    if (value['engine_version'], value['python_implementation'], value['python_version']) != (
            abmseed.__version__, platform.python_implementation(), platform.python_version()):
        raise ValueError('intervention runtime differs')
    if canonical(apply(value['source'], value['name'], value['parameters'])) != canonical(value['result']):
        raise ValueError('intervention replay differs')
    return value


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('apply', 'record', 'inspect'):
        raise SystemExit('usage: python -m tools.experiment.network_interventions apply|record|inspect < request.json')
    request = load_json(sys.stdin)
    result = inspect_record(request) if sys.argv[1] == 'inspect' else (apply if sys.argv[1] == 'apply' else record)(**request)
    json.dump(result, sys.stdout, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
