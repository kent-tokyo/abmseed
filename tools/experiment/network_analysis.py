"""Deterministic analysis and transformations of network snapshots.

Operations use unweighted simple graphs and preserve stable node IDs. Snapshot
integrity and engine compatibility are checked before each operation.
"""

from collections import deque
import json
import sys

from . import network_snapshot as ns
from .digest import load_json


def _read(snapshot, *, directed=None):
    value = ns.inspect(snapshot)
    removed = set(value["removed"])
    nodes = [n for n in range(value["slots"]) if n not in removed]
    out = {n: set() for n in nodes}
    inc = {n: set() for n in nodes}
    for a, b in value["edges"]:
        out[a].add(b)
        inc[b].add(a)
        if not value["directed"]:
            out[b].add(a)
            inc[a].add(b)
    if directed is True:
        _directed(value)
    elif directed is False:
        _undirected(value)
    return value, out, inc


def _node(node, adjacency):
    if type(node) is not int or node not in adjacency:
        raise ValueError("node must be a live integer ID")


def _undirected(value):
    if value["directed"]:
        raise ValueError("operation requires an undirected graph")


def _directed(value):
    if not value["directed"]:
        raise ValueError("operation requires a directed graph")


def _snapshot(value, edges, removed=None):
    return ns.create(
        value["directed"],
        value["slots"],
        value["removed"] if removed is None else removed,
        [list(e) for e in sorted(edges)],
    )


def transpose(snapshot):
    value, _, _ = _read(snapshot)
    return _snapshot(value, [(b, a) for a, b in value["edges"]])


def induced(snapshot, nodes):
    value, out, _ = _read(snapshot)
    if (
        not isinstance(nodes, list)
        or any(type(n) is not int or n not in out for n in nodes)
        or len(set(nodes)) != len(nodes)
    ):
        raise ValueError("nodes must be distinct live IDs")
    keep = set(nodes)
    removed = [n for n in range(value["slots"]) if n not in keep]
    return _snapshot(
        value, [e for e in value["edges"] if e[0] in keep and e[1] in keep], removed
    )


def _set_operation(left, right, op):
    a, _, _ = _read(left)
    b, _, _ = _read(right)
    if any(a[k] != b[k] for k in ("directed", "slots", "removed")):
        raise ValueError("graphs must have matching node IDs and direction")
    return _snapshot(a, op(set(map(tuple, a["edges"])), set(map(tuple, b["edges"]))))


def union(left, right):
    return _set_operation(left, right, set.union)


def intersection(left, right):
    return _set_operation(left, right, set.intersection)


def difference(left, right):
    return _set_operation(left, right, set.difference)


def _bfs(adjacency, start):
    _node(start, adjacency)
    distance = {start: 0}
    paths = {start: 1}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for target in sorted(adjacency[node]):
            if target not in distance:
                distance[target] = distance[node] + 1
                paths[target] = paths[node]
                queue.append(target)
            elif distance[target] == distance[node] + 1:
                paths[target] += paths[node]
    return distance, paths


def reachable(snapshot, start):
    _, out, _ = _read(snapshot)
    return sorted(_bfs(out, start)[0])


def ancestors(snapshot, target):
    _, _, inc = _read(snapshot)
    return sorted(_bfs(inc, target)[0])


def distances(snapshot, start):
    _, out, _ = _read(snapshot)
    distance, _ = _bfs(out, start)
    return [{"node": n, "distance": distance.get(n)} for n in out]


def shortest_path_counts(snapshot, start):
    _, out, _ = _read(snapshot)
    _, paths = _bfs(out, start)
    return [{"node": n, "count": paths.get(n, 0)} for n in out]


def bipartition(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    color = {}
    for root in out:
        if root in color:
            continue
        color[root] = 0
        queue = deque([root])
        while queue:
            node = queue.popleft()
            for target in sorted(out[node]):
                if target not in color:
                    color[target] = 1 - color[node]
                    queue.append(target)
                elif color[target] == color[node]:
                    return None
    return [[n for n in out if color[n] == k] for k in (0, 1)]


def greedy_coloring(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    colors = {}
    for node in out:
        used = {colors[other] for other in out[node] if other in colors}
        color = 0
        while color in used:
            color += 1
        colors[node] = color
    return [{"node": n, "color": colors[n]} for n in out]


def _triangles(out):
    return {
        node: sum(len(out[node] & out[other]) for other in out[node]) // 2
        for node in out
    }


def triangles(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    counts = _triangles(out)
    return [{"node": n, "triangles": counts[n]} for n in out]


def local_clustering(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    counts = _triangles(out)
    return [
        {
            "node": n,
            "coefficient": (
                2 * counts[n] / (len(out[n]) * (len(out[n]) - 1))
                if len(out[n]) >= 2
                else 0.0
            ),
        }
        for n in out
    ]


def average_clustering(snapshot):
    rows = local_clustering(snapshot)
    return sum(r["coefficient"] for r in rows) / len(rows) if rows else None


def _component_count(out, excluded_node=None, excluded_edge=None):
    remaining = set(out)
    if excluded_node is not None:
        remaining.remove(excluded_node)
    count = 0
    while remaining:
        count += 1
        stack = [remaining.pop()]
        while stack:
            node = stack.pop()
            for other in out[node]:
                if excluded_edge is not None and {node, other} == excluded_edge:
                    continue
                if other in remaining:
                    remaining.remove(other)
                    stack.append(other)
    return count


def articulation_points(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    baseline = _component_count(out)
    return [n for n in out if _component_count(out, excluded_node=n) > baseline]


def bridges(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    baseline = _component_count(out)
    return [
        e
        for e in value["edges"]
        if _component_count(out, excluded_edge=set(e)) > baseline
    ]


def core_numbers(snapshot):
    value, out, _ = _read(snapshot, directed=False)
    remaining = {n: set(neighbors) for n, neighbors in out.items()}
    result = {}
    level = 0
    while remaining:
        node = min(remaining, key=lambda n: (len(remaining[n]), n))
        level = max(level, len(remaining[node]))
        result[node] = level
        for neighbor in remaining[node]:
            remaining[neighbor].remove(node)
        del remaining[node]
    return [{"node": n, "core": result[n]} for n in out]


def k_core(snapshot, k):
    if type(k) is not int or k < 0:
        raise ValueError("k must be a nonnegative integer")
    return induced(
        snapshot, [r["node"] for r in core_numbers(snapshot) if r["core"] >= k]
    )


def _topological_generations(out, inc):
    degrees = {n: len(inc[n]) for n in out}
    ready = sorted(n for n in out if degrees[n] == 0)
    generations = []
    count = 0
    while ready:
        generations.append(ready)
        count += len(ready)
        next_ready = []
        for node in ready:
            for target in out[node]:
                degrees[target] -= 1
                if degrees[target] == 0:
                    next_ready.append(target)
        ready = sorted(next_ready)
    return generations if count == len(out) else None



def topological_generations(snapshot):
    _, out, inc = _read(snapshot, directed=True)
    return _topological_generations(out, inc)


def transitive_reduction(snapshot):
    value, out, inc = _read(snapshot, directed=True)
    if _topological_generations(out, inc) is None:
        raise ValueError("transitive reduction requires an acyclic graph")
    keep = []
    for a, b in value["edges"]:
        others = out[a] - {b}
        redundant = any(b in _bfs(out, n)[0] for n in others)
        if not redundant:
            keep.append((a, b))
    return _snapshot(value, keep)


def main():
    single = {
        "transpose": transpose,
        "bipartition": bipartition,
        "coloring": greedy_coloring,
        "triangles": triangles,
        "clustering": local_clustering,
        "average-clustering": average_clustering,
        "articulation": articulation_points,
        "bridges": bridges,
        "cores": core_numbers,
        "generations": topological_generations,
        "reduction": transitive_reduction,
    }
    pairs = {"union": union, "intersection": intersection, "difference": difference}
    nodes = {
        "reachable": reachable,
        "ancestors": ancestors,
        "distances": distances,
        "path-counts": shortest_path_counts,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(single) | set(pairs) | set(
        nodes
    ) | {"induced", "k-core"}:
        raise SystemExit("usage: python -m tools.experiment.network_analysis COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command in single:
        result = single[command](data)
    elif command in pairs:
        result = pairs[command](data["left"], data["right"])
    elif command in nodes:
        result = nodes[command](data["snapshot"], data["node"])
    elif command == "induced":
        result = induced(data["snapshot"], data["nodes"])
    else:
        result = k_core(data["snapshot"], data["k"])
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
