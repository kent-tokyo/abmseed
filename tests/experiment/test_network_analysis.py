import copy
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from tools.experiment import network_analysis as a, network_snapshot as n


def graph(directed, count, edges, removed=None):
    return n.create(directed, count, removed or [], [list(e) for e in edges])


def components(nodes, edges):
    adjacency = {i: set() for i in nodes}
    for x, y in edges:
        adjacency[x].add(y)
        adjacency[y].add(x)
    groups = 0
    seen = set()
    for root in nodes:
        if root in seen:
            continue
        groups += 1
        seen.add(root)
        pending = [root]
        while pending:
            for other in adjacency[pending.pop()]:
                if other not in seen:
                    seen.add(other)
                    pending.append(other)
    return groups


def reachability(count, edges):
    reach = [[i == j or (i, j) in edges for j in range(count)] for i in range(count)]
    for k in range(count):
        for i in range(count):
            for j in range(count):
                reach[i][j] |= reach[i][k] and reach[k][j]
    return reach


class NetworkAnalysisTests(unittest.TestCase):
    def test_reduction_validates_snapshot_once(self):
        source = graph(True, 4, [(0, 1), (0, 2), (1, 2), (2, 3), (0, 3)])
        with patch.object(a.ns, 'inspect', wraps=n.inspect) as inspect:
            result = a.transitive_reduction(source)
            self.assertEqual(inspect.call_count, 1)
        self.assertEqual(n.inspect(result)['edges'], [[0, 1], [1, 2], [2, 3]])
        with self.assertRaisesRegex(ValueError, 'acyclic'):
            a.transitive_reduction(graph(True, 2, [(0, 1), (1, 0)]))

    def test_transformations(self):
        s = graph(True, 5, [(0, 2), (2, 3)], [1])
        self.assertEqual(n.inspect(a.transpose(s))["edges"], [[2, 0], [3, 2]])
        self.assertEqual(a.transpose(a.transpose(s)), s)
        sub = n.inspect(a.induced(s, [0, 2, 4]))
        self.assertEqual(sub["removed"], [1, 3])
        self.assertEqual(sub["edges"], [[0, 2]])
        other = graph(True, 5, [(0, 2), (3, 4)], [1])
        self.assertEqual(
            n.inspect(a.union(s, other))["edges"], [[0, 2], [2, 3], [3, 4]]
        )
        self.assertEqual(n.inspect(a.intersection(s, other))["edges"], [[0, 2]])
        self.assertEqual(n.inspect(a.difference(s, other))["edges"], [[2, 3]])
        self.assertEqual(n.inspect(s)["edges"], [[0, 2], [2, 3]])
        for nodes in ([0, 0], [1], [True], [-1], "0"):
            with self.assertRaises(ValueError):
                a.induced(s, nodes)
        with self.assertRaises(ValueError):
            a.union(s, graph(True, 5, [], []))
        with self.assertRaises(ValueError):
            a.union(s, graph(False, 5, [], [1]))

    def test_traversal(self):
        s = graph(True, 6, [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4)], [5])
        self.assertEqual(a.reachable(s, 0), [0, 1, 2, 3, 4])
        self.assertEqual(a.ancestors(s, 3), [0, 1, 2, 3])
        self.assertEqual([r["distance"] for r in a.distances(s, 0)], [0, 1, 1, 2, 3])
        self.assertEqual(
            [r["count"] for r in a.shortest_path_counts(s, 0)], [1, 1, 1, 2, 2]
        )
        self.assertEqual(
            [r["distance"] for r in a.distances(s, 4)], [None, None, None, None, 0]
        )
        for node in (True, 5, -1, "0"):
            with self.assertRaises(ValueError):
                a.reachable(s, node)

    def test_graph_measures(self):
        s = graph(False, 6, [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4)])
        self.assertIsNone(a.bipartition(s))
        self.assertEqual([r["color"] for r in a.greedy_coloring(s)], [0, 1, 2, 0, 1, 0])
        self.assertEqual([r["triangles"] for r in a.triangles(s)], [1, 1, 1, 0, 0, 0])
        self.assertAlmostEqual(a.local_clustering(s)[2]["coefficient"], 1 / 3)
        self.assertAlmostEqual(a.average_clustering(s), (1 + 1 + 1 / 3) / 6)
        self.assertEqual(a.articulation_points(s), [2, 3])
        self.assertEqual(a.bridges(s), [[2, 3], [3, 4]])
        self.assertEqual([r["core"] for r in a.core_numbers(s)], [2, 2, 2, 1, 1, 0])
        core = n.inspect(a.k_core(s, 2))
        self.assertEqual(core["removed"], [3, 4, 5])
        self.assertEqual(core["edges"], [[0, 1], [0, 2], [1, 2]])
        self.assertIsNone(a.average_clustering(graph(False, 0, [])))
        self.assertEqual(a.bipartition(graph(False, 0, [])), [[], []])
        with self.assertRaises(ValueError):
            a.k_core(s, True)
        with self.assertRaises(ValueError):
            a.triangles(graph(True, 2, []))

    def test_dag(self):
        s = graph(True, 5, [(0, 1), (0, 2), (1, 2), (1, 3), (2, 3), (0, 3)])
        self.assertEqual(a.topological_generations(s), [[0, 4], [1], [2], [3]])
        self.assertEqual(
            n.inspect(a.transitive_reduction(s))["edges"], [[0, 1], [1, 2], [2, 3]]
        )
        cycle = graph(True, 3, [(0, 1), (1, 2), (2, 0)])
        self.assertIsNone(a.topological_generations(cycle))
        with self.assertRaises(ValueError):
            a.transitive_reduction(cycle)
        with self.assertRaises(ValueError):
            a.topological_generations(graph(False, 0, []))

    def test_integrity_and_cli(self):
        s = graph(False, 3, [(0, 1)])
        broken = copy.deepcopy(s)
        broken["payload"]["edges"] = []
        with self.assertRaises(ValueError):
            a.bridges(broken)
        proc = subprocess.run(
            [sys.executable, "-m", "tools.experiment.network_analysis", "bridges"],
            input=json.dumps(s),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout), [[0, 1]])
        proc = subprocess.run(
            [sys.executable, "-m", "tools.experiment.network_analysis", "reachable"],
            input=json.dumps({"snapshot": s, "node": 0}),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout), [0, 1])

    def test_cli_supports_all_commands(self):
        undirected = graph(False, 3, [(0, 1), (1, 2)])
        directed = graph(True, 3, [(0, 1), (1, 2), (0, 2)])
        calls = {
            "transpose": directed,
            "induced": {"snapshot": undirected, "nodes": [0, 1]},
            "union": {"left": undirected, "right": undirected},
            "intersection": {"left": undirected, "right": undirected},
            "difference": {"left": undirected, "right": undirected},
            "reachable": {"snapshot": directed, "node": 0},
            "ancestors": {"snapshot": directed, "node": 2},
            "distances": {"snapshot": directed, "node": 0},
            "path-counts": {"snapshot": directed, "node": 0},
            "bipartition": undirected,
            "coloring": undirected,
            "triangles": undirected,
            "clustering": undirected,
            "average-clustering": undirected,
            "articulation": undirected,
            "bridges": undirected,
            "cores": undirected,
            "k-core": {"snapshot": undirected, "k": 1},
            "generations": directed,
            "reduction": directed,
        }
        self.assertEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.network_analysis",
                        command,
                    ],
                    input=json.dumps(data),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                json.loads(proc.stdout)

    def test_all_small_undirected_graphs_against_component_oracle(self):
        nodes = list(range(4))
        possible = [(i, j) for i in nodes for j in nodes if i < j]
        for mask in range(1 << len(possible)):
            edges = [e for i, e in enumerate(possible) if mask & (1 << i)]
            snapshot = graph(False, 4, edges)
            base = components(nodes, edges)
            cut = [
                v
                for v in nodes
                if components(
                    [x for x in nodes if x != v], [e for e in edges if v not in e]
                )
                > base
            ]
            bridges = [
                list(e)
                for e in edges
                if components(nodes, [x for x in edges if x != e]) > base
            ]
            self.assertEqual(a.articulation_points(snapshot), cut, mask)
            self.assertEqual(a.bridges(snapshot), bridges, mask)
            for row in a.triangles(snapshot):
                node = row["node"]
                expected = sum(
                    1
                    for i in nodes
                    for j in nodes
                    if i < j
                    and i != node
                    and j != node
                    and tuple(sorted((node, i))) in edges
                    and tuple(sorted((node, j))) in edges
                    and (i, j) in edges
                )
                self.assertEqual(row["triangles"], expected, mask)

    def test_all_small_cores_and_bipartitions(self):
        nodes = list(range(4))
        possible = [(i, j) for i in nodes for j in nodes if i < j]
        for mask in range(1 << len(possible)):
            edges = [e for i, e in enumerate(possible) if mask & (1 << i)]
            snapshot = graph(False, 4, edges)
            partition = a.bipartition(snapshot)
            possible_coloring = any(
                all(((colors >> x) & 1) != ((colors >> y) & 1) for x, y in edges)
                for colors in range(1 << len(nodes))
            )
            self.assertEqual(partition is not None, possible_coloring, mask)
            if partition is not None:
                left, right = map(set, partition)
                self.assertEqual(left | right, set(nodes))
                self.assertTrue(all((x in left) != (y in left) for x, y in edges))
            cores = {row["node"]: row["core"] for row in a.core_numbers(snapshot)}
            for k in range(5):
                remaining = set(nodes)
                while True:
                    drop = {
                        v
                        for v in remaining
                        if sum(
                            v in e and e[0] in remaining and e[1] in remaining
                            for e in edges
                        )
                        < k
                    }
                    if not drop:
                        break
                    remaining -= drop
                self.assertEqual(
                    {v for v in nodes if cores[v] >= k}, remaining, (mask, k)
                )
                reduced = n.inspect(a.k_core(snapshot, k))
                self.assertEqual(
                    set(nodes) - set(reduced["removed"]), remaining, (mask, k)
                )

    def test_all_four_node_dags_transitive_reduction(self):
        nodes = list(range(4))
        possible = [(i, j) for i in nodes for j in nodes if i != j]
        for mask in range(1 << len(possible)):
            edges = [e for i, e in enumerate(possible) if mask & (1 << i)]
            reach = reachability(4, edges)
            cyclic = any(
                i != j and reach[i][j] and reach[j][i] for i in nodes for j in nodes
            )
            snapshot = graph(True, 4, edges)
            generations = a.topological_generations(snapshot)
            if cyclic:
                self.assertIsNone(generations, mask)
                continue
            reduced = [
                tuple(e) for e in n.inspect(a.transitive_reduction(snapshot))["edges"]
            ]
            self.assertEqual(reach, reachability(4, reduced), mask)
            for edge in reduced:
                self.assertNotEqual(
                    reach, reachability(4, [e for e in reduced if e != edge]), mask
                )
            generation = {v: i for i, row in enumerate(generations) for v in row}
            self.assertTrue(all(generation[x] < generation[y] for x, y in edges), mask)


if __name__ == "__main__":
    unittest.main()
