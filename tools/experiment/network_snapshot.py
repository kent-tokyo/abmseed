"""Portable, deterministic snapshots and analysis for native abmseed graphs.

Snapshots retain allocated ID slots and removed IDs. The SHA-256 digest detects
changes but is not a signature. Operations return new snapshots and never
renumber live nodes. Directed component analysis distinguishes weak and strong
connectivity. A topological order exists only for directed acyclic graphs.
"""

import copy
import csv
import heapq
import json
import sys
import abmseed
from .digest import load_json, verify, wrap


_KIND = "abmseed-network-snapshot"
_FIELDS = {
    "format_version",
    "kind",
    "engine_version",
    "directed",
    "slots",
    "removed",
    "edges",
}


def _node(value, slots):
    if type(value) is not int or not 0 <= value < slots:
        raise ValueError("invalid node ID")
    return value


def _normalize(directed, slots, removed, edges):
    if type(directed) is not bool:
        raise ValueError("directed must be a boolean")
    if type(slots) is not int or not 0 <= slots <= 2**32:
        raise ValueError("slots must fit the graph ID space")
    if not isinstance(removed, list) or not isinstance(edges, list):
        raise ValueError("removed and edges must be arrays")
    missing = [_node(x, slots) for x in removed]
    if len(set(missing)) != len(missing):
        raise ValueError("duplicate removed node")
    deleted = set(missing)
    normalized = []
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2:
            raise ValueError("edge must contain two node IDs")
        a, b = (_node(x, slots) for x in edge)
        if a == b or a in deleted or b in deleted:
            raise ValueError("self edge or removed endpoint")
        if not directed and b < a:
            a, b = b, a
        normalized.append((a, b))
    if len(set(normalized)) != len(normalized):
        raise ValueError("duplicate edge")
    return sorted(missing), [list(edge) for edge in sorted(normalized)]


def create(directed, slots, removed, edges):
    deleted, links = _normalize(directed, slots, removed, edges)
    return wrap(
        {
            "format_version": 1,
            "kind": _KIND,
            "engine_version": abmseed.__version__,
            "directed": directed,
            "slots": slots,
            "removed": deleted,
            "edges": links,
        }
    )


def inspect(envelope):
    value = verify(envelope)
    if (
        not isinstance(value, dict)
        or set(value) != _FIELDS
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != _KIND
    ):
        raise ValueError("invalid network snapshot")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version mismatch")
    removed, edges = _normalize(
        value["directed"], value["slots"], value["removed"], value["edges"]
    )
    if removed != value["removed"] or edges != value["edges"]:
        raise ValueError("noncanonical network snapshot")
    return copy.deepcopy(value)


def _graph(value):
    graph = abmseed.DirectedGraph() if value["directed"] else abmseed.Graph()
    for _ in range(value["slots"]):
        graph.add_node()
    for node in value["removed"]:
        graph.remove_node(node)
    for a, b in value["edges"]:
        graph.add_edge(a, b)
    return graph


def add_node(snapshot):
    value = inspect(snapshot)
    if value["slots"] >= 2**32:
        raise ValueError("node ID space exhausted")
    node = value["slots"]
    return {
        "node": node,
        "snapshot": create(
            value["directed"], node + 1, value["removed"], value["edges"]
        ),
    }


def remove_node(snapshot, node):
    value = inspect(snapshot)
    _node(node, value["slots"])
    if node in value["removed"]:
        raise ValueError("node already removed")
    edges = [e for e in value["edges"] if node not in e]
    return create(value["directed"], value["slots"], value["removed"] + [node], edges)


def add_edge(snapshot, a, b):
    value = inspect(snapshot)
    return create(
        value["directed"], value["slots"], value["removed"], value["edges"] + [[a, b]]
    )


def remove_edge(snapshot, a, b):
    value = inspect(snapshot)
    _node(a, value["slots"])
    _node(b, value["slots"])
    if a == b or a in value["removed"] or b in value["removed"]:
        raise ValueError("self edge or removed endpoint")
    if not value["directed"] and b < a:
        a, b = b, a
    if [a, b] not in value["edges"]:
        raise ValueError("edge does not exist")
    return create(
        value["directed"],
        value["slots"],
        value["removed"],
        [e for e in value["edges"] if e != [a, b]],
    )


def shortest_path(snapshot, start, end):
    value = inspect(snapshot)
    _node(start, value["slots"])
    _node(end, value["slots"])
    if start in value["removed"] or end in value["removed"]:
        raise ValueError("removed endpoint")
    return _graph(value).shortest_path(start, end)


def components(snapshot):
    value = inspect(snapshot)
    graph = _graph(value)
    return (
        graph.weakly_connected_components()
        if value["directed"]
        else graph.connected_components()
    )


def degrees(snapshot):
    value = inspect(snapshot)
    graph = _graph(value)
    deleted = set(value["removed"])
    rows = []
    for node in range(value["slots"]):
        if node in deleted:
            continue
        if value["directed"]:
            rows.append(
                {
                    "node": node,
                    "in_degree": len(graph.predecessors(node)),
                    "out_degree": len(graph.successors(node)),
                }
            )
        else:
            rows.append({"node": node, "degree": len(graph.neighbors(node))})
    return rows


def topological_order(snapshot):
    value = inspect(snapshot)
    if not value["directed"]:
        raise ValueError("topological order requires a directed graph")
    graph = _graph(value)
    deleted = set(value["removed"])
    nodes = [node for node in range(value["slots"]) if node not in deleted]
    incoming = {node: len(graph.predecessors(node)) for node in nodes}
    available = [node for node in nodes if incoming[node] == 0]
    heapq.heapify(available)
    order = []
    while available:
        node = heapq.heappop(available)
        order.append(node)
        for target in graph.successors(node):
            incoming[target] -= 1
            if incoming[target] == 0:
                heapq.heappush(available, target)
    return order if len(order) == len(nodes) else None


def strong_components(snapshot):
    value = inspect(snapshot)
    if not value["directed"]:
        raise ValueError("strong connectivity requires a directed graph")
    graph = _graph(value)
    deleted = set(value["removed"])
    nodes = [node for node in range(value["slots"]) if node not in deleted]
    seen = set()
    finish = []
    for root in nodes:
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(graph.successors(root)))]
        while stack:
            node, adjacent = stack[-1]
            target = next(adjacent, None)
            if target is None:
                finish.append(node)
                stack.pop()
            elif target not in seen:
                seen.add(target)
                stack.append((target, iter(graph.successors(target))))
    seen.clear()
    result = []
    for root in reversed(finish):
        if root in seen:
            continue
        seen.add(root)
        stack = [root]
        component = []
        while stack:
            node = stack.pop()
            component.append(node)
            for source in graph.predecessors(node):
                if source not in seen:
                    seen.add(source)
                    stack.append(source)
        result.append(sorted(component))
    return sorted(result, key=lambda group: group[0])


def summary(snapshot):
    value = inspect(snapshot)
    rows = degrees(snapshot)
    nodes = len(rows)
    edges = len(value["edges"])
    possible = nodes * (nodes - 1) if value["directed"] else nodes * (nodes - 1) // 2
    return {
        "format_version": 1,
        "digest": snapshot["digest"],
        "directed": value["directed"],
        "allocated_slots": value["slots"],
        "nodes": nodes,
        "removed": len(value["removed"]),
        "edges": edges,
        "density": edges / possible if possible else None,
        "components": components(snapshot),
    }


def write_nodes(snapshot, output):
    value = inspect(snapshot)
    fields = (
        ["node", "in_degree", "out_degree"] if value["directed"] else ["node", "degree"]
    )
    rows = degrees(snapshot)
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_edges(snapshot, output):
    value = inspect(snapshot)
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["source", "target"])
    writer.writerows(value["edges"])


def main():
    commands = (
        "create",
        "inspect",
        "add-node",
        "remove-node",
        "add-edge",
        "remove-edge",
        "path",
        "components",
        "degrees",
        "topological",
        "strong",
        "summary",
        "nodes-csv",
        "edges-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.network_snapshot " + "|".join(commands)
        )
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "create":
        result = create(*(data[k] for k in ("directed", "slots", "removed", "edges")))
    elif command == "inspect":
        result = inspect(data)
    elif command == "add-node":
        result = add_node(data)
    elif command == "remove-node":
        result = remove_node(data["snapshot"], data["node"])
    elif command == "add-edge":
        result = add_edge(data["snapshot"], data["source"], data["target"])
    elif command == "remove-edge":
        result = remove_edge(data["snapshot"], data["source"], data["target"])
    elif command == "path":
        result = shortest_path(data["snapshot"], data["start"], data["end"])
    elif command == "components":
        result = components(data)
    elif command == "degrees":
        result = degrees(data)
    elif command == "topological":
        result = topological_order(data)
    elif command == "strong":
        result = strong_components(data)
    elif command == "summary":
        result = summary(data)
    elif command == "nodes-csv":
        write_nodes(data, sys.stdout)
        return
    else:
        write_edges(data, sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
