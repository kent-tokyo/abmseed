"""Reproducible interventions on directed network snapshots.

All functions return a new snapshot with stable node IDs. Edges are ordered
pairs. Limits apply before allocating derived graphs or candidate pairs.
"""
import random
from . import network_snapshot as ns

MAX_SLOTS = 5000
MAX_EDGES = 100_000
MAX_CANDIDATES = 1_000_000


def _read(snapshot):
    value = ns.inspect(snapshot)
    if not value['directed']:
        raise ValueError('intervention requires a directed graph')
    if value['slots'] > MAX_SLOTS or len(value['edges']) > MAX_EDGES:
        raise ValueError('snapshot exceeds intervention limits')
    removed = set(value['removed'])
    nodes = set(range(value['slots'])) - removed
    return value, nodes, set(map(tuple, value['edges']))


def _save(value, nodes, edges):
    if len(edges) > MAX_EDGES:
        raise ValueError('result exceeds edge limit')
    removed = sorted(set(range(value['slots'])) - nodes)
    return ns.create(True, value['slots'], removed, [list(edge) for edge in sorted(edges)])


def _nodes(raw, live):
    if not isinstance(raw, (list, tuple)) or any(type(node) is not int or node not in live for node in raw) or len(set(raw)) != len(raw):
        raise ValueError('nodes must be distinct live IDs')
    return set(raw)


def _arcs(raw, nodes):
    if not isinstance(raw, (list, tuple)) or len(raw) > MAX_EDGES:
        raise ValueError('arcs must be an array within the edge limit')
    result = set()
    for edge in raw:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            raise ValueError('arcs must contain pairs')
        a, b = edge
        if type(a) is not int or type(b) is not int or a not in nodes or b not in nodes or a == b:
            raise ValueError('arcs must connect distinct live nodes')
        if (a, b) in result:
            raise ValueError('arcs must be distinct')
        result.add((a, b))
    return result


def _groups(a, b, nodes):
    a, b = _nodes(a, nodes), _nodes(b, nodes)
    if a & b: raise ValueError('groups must be disjoint')
    return a, b


def _sample(items, count, seed):
    if type(count) is not int or not 0 <= count <= len(items):
        raise ValueError('count exceeds available items')
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('seed must fit an unsigned 64-bit integer')
    return set(random.Random(seed).sample(sorted(items), count))


def _removed(value, nodes, edges, selected):
    remaining = nodes - selected
    return _save(value, remaining, {(a,b) for a,b in edges if a in remaining and b in remaining})


def _isolated(value, nodes, edges, selected):
    return _save(value, nodes, {(a,b) for a,b in edges if a not in selected and b not in selected})


def _rank(nodes, edges, count, inbound):
    if type(count) is not int or not 0 <= count <= len(nodes):
        raise ValueError('count exceeds available nodes')
    degree = dict.fromkeys(nodes, 0)
    for a, b in edges: degree[b if inbound else a] += 1
    return set(sorted(nodes, key=lambda n: (-degree[n], n))[:count])


def remove_nodes(snapshot, nodes):
    value, live, edges = _read(snapshot)
    return _removed(value, live, edges, _nodes(nodes, live))


def isolate_nodes(snapshot, nodes):
    value, live, edges = _read(snapshot)
    return _isolated(value, live, edges, _nodes(nodes, live))


def suppress_incoming(snapshot, nodes):
    value, live, edges = _read(snapshot)
    selected = _nodes(nodes, live)
    return _save(value, live, {(a,b) for a,b in edges if b not in selected})


def suppress_outgoing(snapshot, nodes):
    value, live, edges = _read(snapshot)
    selected = _nodes(nodes, live)
    return _save(value, live, {(a,b) for a,b in edges if a not in selected})


def suppress_between(snapshot, sources, targets):
    value, live, edges = _read(snapshot)
    sources, targets = _groups(sources, targets, live)
    return _save(value, live, {(a,b) for a,b in edges if not (a in sources and b in targets)})


def suppress_within(snapshot, nodes):
    value, live, edges = _read(snapshot)
    selected = _nodes(nodes, live)
    return _save(value, live, {(a,b) for a,b in edges if not (a in selected and b in selected)})


def add_between(snapshot, sources, targets):
    value, live, edges = _read(snapshot)
    sources, targets = _groups(sources, targets, live)
    if len(sources)*len(targets) > MAX_CANDIDATES: raise ValueError('candidate pair budget exceeded')
    for a in sources:
        for b in targets:
            edges.add((a,b))
            if len(edges) > MAX_EDGES: raise ValueError('result exceeds edge limit')
    return _save(value, live, edges)


def reciprocate(snapshot):
    value, live, edges = _read(snapshot)
    return _save(value, live, edges | {(b,a) for a,b in edges})


def keep_reciprocal(snapshot):
    value, live, edges = _read(snapshot)
    return _save(value, live, {(a,b) for a,b in edges if (b,a) in edges})


def drop_reciprocal(snapshot):
    value, live, edges = _read(snapshot)
    return _save(value, live, {(a,b) for a,b in edges if (b,a) not in edges})


def _reverse(value, live, edges, selected):
    if not selected <= edges: raise ValueError('selected arc is absent')
    reverse = {(b,a) for a,b in selected}
    remaining = edges - selected
    if reverse & remaining: raise ValueError('reversal would merge an existing arc')
    return _save(value, live, remaining | reverse)


def reverse_selected(snapshot, arcs):
    value, live, edges = _read(snapshot)
    return _reverse(value, live, edges, _arcs(arcs, live))


def reverse_within(snapshot, nodes):
    value, live, edges = _read(snapshot)
    selected = _nodes(nodes, live)
    return _reverse(value, live, edges, {(a,b) for a,b in edges if a in selected and b in selected})


def remove_arcs(snapshot, arcs):
    value, live, edges = _read(snapshot)
    selected = _arcs(arcs, live)
    if not selected <= edges: raise ValueError('selected arc is absent')
    return _save(value, live, edges - selected)


def add_arcs(snapshot, arcs):
    value, live, edges = _read(snapshot)
    selected = _arcs(arcs, live)
    if selected & edges: raise ValueError('arc already exists')
    return _save(value, live, edges | selected)


def remove_random_nodes(snapshot, count, seed):
    value, live, edges = _read(snapshot)
    return _removed(value, live, edges, _sample(live, count, seed))


def remove_random_arcs(snapshot, count, seed):
    value, live, edges = _read(snapshot)
    return _save(value, live, edges - _sample(edges, count, seed))


def remove_high_in_degree(snapshot, count):
    value, live, edges = _read(snapshot)
    return _removed(value, live, edges, _rank(live, edges, count, True))


def remove_high_out_degree(snapshot, count):
    value, live, edges = _read(snapshot)
    return _removed(value, live, edges, _rank(live, edges, count, False))


def isolate_high_in_degree(snapshot, count):
    value, live, edges = _read(snapshot)
    return _isolated(value, live, edges, _rank(live, edges, count, True))


def isolate_high_out_degree(snapshot, count):
    value, live, edges = _read(snapshot)
    return _isolated(value, live, edges, _rank(live, edges, count, False))
