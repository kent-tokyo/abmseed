"""Time-indexed analysis of abmseed network snapshots.

One temporal traversal may use at most one edge per frame. Waiting is possible
only while the node remains present in every observed frame.
"""
import copy
import csv
import io

from . import network_snapshot as ns
from .digest import canonical, verify, wrap

_MAX_FRAMES = 500
_MAX_SLOTS = 10_000
_MAX_EDGES = 100_000
_MAX_TICK = 2**63 - 1


def _tick(value):
    if type(value) is not int or not 0 <= value <= _MAX_TICK:
        raise ValueError('tick must be a nonnegative integer fitting i64')
    return value


def _snapshot(snapshot):
    # Guard slot and edge limits before downstream graph operations allocate.
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get('payload'), dict):
        raise ValueError('invalid snapshot')
    raw = snapshot['payload']
    if type(raw.get('slots')) is not int or not 0 <= raw['slots'] <= _MAX_SLOTS or not isinstance(raw.get('edges'), list) or len(raw['edges']) > _MAX_EDGES:
        raise ValueError('snapshot exceeds resource limits')
    return ns.inspect(snapshot)


def _normalize(frames):
    if not isinstance(frames, list) or not 1 <= len(frames) <= _MAX_FRAMES:
        raise ValueError('expected 1 to 500 frames')
    result = []
    previous = -1
    directed = None
    edge_count = 0
    slot_count = 0
    for frame in frames:
        if not isinstance(frame, dict) or set(frame) != {'tick', 'snapshot'}:
            raise ValueError('invalid frame')
        tick = _tick(frame['tick'])
        if tick <= previous:
            raise ValueError('ticks must be strictly increasing')
        value = _snapshot(frame['snapshot'])
        if directed is None:
            directed = value['directed']
        elif directed != value['directed']:
            raise ValueError('all snapshots must have the same direction')
        edge_count += len(value['edges'])
        slot_count += value['slots']
        if edge_count > _MAX_EDGES or slot_count > 100_000:
            raise ValueError('timeline exceeds resource budget')
        result.append({'tick': tick, 'snapshot': copy.deepcopy(frame['snapshot'])})
        previous = tick
    return result


def create(frames):
    """Create an integrity-checked timeline from native snapshot envelopes."""
    return wrap({'kind': 'abmseed-temporal-network', 'version': 1, 'frames': _normalize(frames)})


def inspect(timeline):
    value = verify(timeline)
    if not isinstance(value, dict) or set(value) != {'kind', 'version', 'frames'} or value['kind'] != 'abmseed-temporal-network' or type(value['version']) is not int or value['version'] != 1:
        raise ValueError('invalid timeline')
    frames = _normalize(value['frames'])
    if canonical(frames) != canonical(value['frames']):
        raise ValueError('noncanonical timeline')
    return copy.deepcopy(value)


def _states(timeline):
    frames = inspect(timeline)['frames']
    output = []
    for frame in frames:
        value = _snapshot(frame['snapshot'])
        deleted = set(value['removed'])
        nodes = set(range(value['slots'])) - deleted
        edges = set(map(tuple, value['edges']))
        output.append((frame['tick'], value, nodes, edges))
    return output


def ticks(timeline):
    return [item[0] for item in _states(timeline)]


def frame(timeline, tick):
    tick = _tick(tick)
    for item in inspect(timeline)['frames']:
        if item['tick'] == tick:
            return item['snapshot']
    raise ValueError('tick not found')


def window(timeline, start, end):
    start, end = _tick(start), _tick(end)
    if start > end:
        raise ValueError('start exceeds end')
    selected = [item for item in inspect(timeline)['frames'] if start <= item['tick'] <= end]
    if not selected:
        raise ValueError('empty window')
    return create(selected)


def _jaccard(left, right):
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def _compare(a, b):
    tick_a, _, nodes_a, edges_a = a
    tick_b, _, nodes_b, edges_b = b
    return {'from_tick': tick_a, 'to_tick': tick_b,
            'nodes_added': sorted(nodes_b - nodes_a), 'nodes_removed': sorted(nodes_a - nodes_b),
            'edges_added': [list(x) for x in sorted(edges_b - edges_a)],
            'edges_removed': [list(x) for x in sorted(edges_a - edges_b)],
            'nodes_retained': len(nodes_a & nodes_b), 'edges_retained': len(edges_a & edges_b),
            'node_jaccard': _jaccard(nodes_a, nodes_b), 'edge_jaccard': _jaccard(edges_a, edges_b),
            'node_retention': len(nodes_a & nodes_b) / len(nodes_a) if nodes_a else None,
            'edge_retention': len(edges_a & edges_b) / len(edges_a) if edges_a else None,
            'node_turnover': len(nodes_a ^ nodes_b), 'edge_turnover': len(edges_a ^ edges_b)}


def changes(timeline):
    """Return node/edge additions, removals, retention, overlap and turnover."""
    states = _states(timeline)
    return [_compare(a, b) for a, b in zip(states, states[1:])]


def compare(timeline, from_tick, to_tick):
    from_tick, to_tick = _tick(from_tick), _tick(to_tick)
    if from_tick >= to_tick:
        raise ValueError('from_tick must precede to_tick')
    states = {s[0]: s for s in _states(timeline)}
    if from_tick not in states or to_tick not in states:
        raise ValueError('tick not found')
    return _compare(states[from_tick], states[to_tick])


def _aggregate(timeline, intersection):
    states = _states(timeline)
    slots = max(s[1]['slots'] for s in states)
    node_sets = [s[2] for s in states]
    edge_sets = [s[3] for s in states]
    nodes = set.intersection(*node_sets) if intersection else set.union(*node_sets)
    edges = set.intersection(*edge_sets) if intersection else set.union(*edge_sets)
    return ns.create(states[0][1]['directed'], slots, sorted(set(range(slots)) - nodes), [list(e) for e in sorted(edges)])


def union_snapshot(timeline):
    return _aggregate(timeline, False)


def intersection_snapshot(timeline):
    return _aggregate(timeline, True)


def summaries(timeline):
    result = []
    for tick, value, nodes, edges in _states(timeline):
        n = len(nodes)
        possible = n * (n - 1) if value['directed'] else n * (n - 1) // 2
        result.append({'tick': tick, 'nodes': n, 'edges': len(edges),
                       'isolates': len(nodes - {node for edge in edges for node in edge}),
                       'density': len(edges) / possible if possible else None})
    return result


def node_history(timeline, node):
    if type(node) is not int or not 0 <= node < _MAX_SLOTS:
        raise ValueError('invalid node')
    result = []
    for tick, value, nodes, edges in _states(timeline):
        present = node in nodes
        outgoing = sum(a == node for a, b in edges) if present else None
        incoming = sum(b == node for a, b in edges) if present else None
        result.append({'tick': tick, 'present': present,
                       'out_degree': outgoing if value['directed'] else (outgoing + incoming if present else None),
                       'in_degree': incoming if value['directed'] else (outgoing + incoming if present else None)})
    return result


def edge_history(timeline, source, target):
    if type(source) is not int or type(target) is not int or not 0 <= source < _MAX_SLOTS or not 0 <= target < _MAX_SLOTS or source == target:
        raise ValueError('invalid edge')
    states = _states(timeline)
    if not states[0][1]['directed'] and source > target:
        source, target = target, source
    return [{'tick': tick, 'endpoints_present': source in nodes and target in nodes,
             'present': (source, target) in edges} for tick, _, nodes, edges in states]


def edge_persistence(timeline):
    states = _states(timeline)
    all_edges = set().union(*(s[3] for s in states))
    result = []
    for source, target in sorted(all_edges):
        present = [s for s in states if (source, target) in s[3]]
        eligible = sum(source in s[2] and target in s[2] for s in states)
        result.append({'source': source, 'target': target, 'frames_present': len(present),
                       'frames_eligible': eligible, 'fraction_all_frames': len(present) / len(states),
                       'fraction_eligible_frames': len(present) / eligible,
                       'first_tick': present[0][0], 'last_tick': present[-1][0]})
    return result


def _temporal_paths(timeline, source, start):
    start = _tick(start)
    if type(source) is not int or not 0 <= source < _MAX_SLOTS:
        raise ValueError('invalid source')
    states = [s for s in _states(timeline) if s[0] >= start]
    if not states or source not in states[0][2]:
        raise ValueError('source must be live in the first selected frame')
    # paths holds only currently available paths; arrivals keeps historical first arrival.
    paths = {source: []}
    arrivals = {source: {'tick': states[0][0], 'path': []}}
    for tick, value, nodes, edges in states:
        paths = {node: path for node, path in paths.items() if node in nodes}
        next_paths = dict(paths)
        links = sorted(edges | {(b, a) for a, b in edges}) if not value['directed'] else sorted(edges)
        for a, b in links:
            if a in paths and b not in next_paths:
                path = paths[a] + [{'tick': tick, 'source': a, 'target': b}]
                next_paths[b] = path
                if b not in arrivals:
                    arrivals[b] = {'tick': tick, 'path': path}
        paths = next_paths
    return arrivals


def earliest_arrivals(timeline, source, start=0):
    arrivals = _temporal_paths(timeline, source, start)
    return [{'node': node, 'tick': arrivals[node]['tick']} for node in sorted(arrivals)]


def foremost_path(timeline, source, target, start=0):
    if type(target) is not int or not 0 <= target < _MAX_SLOTS:
        raise ValueError('invalid target')
    return copy.deepcopy(_temporal_paths(timeline, source, start).get(target))


def summaries_csv(timeline):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['tick', 'nodes', 'edges', 'isolates', 'density'], lineterminator='\n')
    writer.writeheader()
    writer.writerows(summaries(timeline))
    return stream.getvalue()


def changes_csv(timeline):
    fields = ['from_tick', 'to_tick', 'nodes_retained', 'edges_retained', 'node_jaccard', 'edge_jaccard', 'node_retention', 'edge_retention', 'node_turnover', 'edge_turnover']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    writer.writerows(changes(timeline))
    return stream.getvalue()


def persistence_csv(timeline):
    fields = ['source', 'target', 'frames_present', 'frames_eligible', 'fraction_all_frames', 'fraction_eligible_frames', 'first_tick', 'last_tick']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(edge_persistence(timeline))
    return stream.getvalue()


def arrivals_csv(timeline, source, start=0):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['node', 'tick'], lineterminator='\n')
    writer.writeheader()
    writer.writerows(earliest_arrivals(timeline, source, start))
    return stream.getvalue()
