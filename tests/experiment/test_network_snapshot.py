import copy
import io
import json
import subprocess
import sys
import unittest

from tools.experiment import network_snapshot as n
from tools.experiment.digest import wrap


class NetworkSnapshotTests(unittest.TestCase):
    def test_canonical_and_stable(self):
        a = n.create(False, 5, [4, 1], [[3, 0], [2, 0]])
        b = n.create(False, 5, [1, 4], [[0, 2], [0, 3]])
        self.assertEqual(a, b)
        self.assertEqual(n.inspect(a)["edges"], [[0, 2], [0, 3]])

    def test_invalid_graphs(self):
        for args in [
            (False, 2, [], [[0, 1], [1, 0]]),
            (True, 2, [], [[0, 0]]),
            (False, 2, [1], [[0, 1]]),
            (True, 2, [0, 0], []),
            (False, True, [], []),
            (False, 2, [], [[True, 1]]),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                n.create(*args)

    def test_integrity_and_version(self):
        s = n.create(False, 2, [], [])
        changed = copy.deepcopy(s)
        changed["payload"]["slots"] = 3
        with self.assertRaises(ValueError):
            n.inspect(changed)
        changed = copy.deepcopy(s["payload"])
        changed["engine_version"] = "different"
        with self.assertRaises(ValueError):
            n.inspect(wrap(changed))
        changed = copy.deepcopy(s["payload"])
        changed["edges"] = [[1, 0]]
        with self.assertRaises(ValueError):
            n.inspect(wrap(changed))

    def test_stable_ids_and_immutability(self):
        original = n.create(False, 4, [], [[0, 1], [1, 2], [2, 3]])
        removed = n.remove_node(original, 1)
        self.assertEqual(n.inspect(removed)["edges"], [[2, 3]])
        added = n.add_node(removed)
        self.assertEqual(added["node"], 4)
        self.assertEqual(n.inspect(added["snapshot"])["removed"], [1])
        self.assertEqual(len(n.inspect(original)["edges"]), 3)
        with self.assertRaises(ValueError):
            n.remove_node(removed, 1)

    def test_edge_mutations(self):
        s = n.create(False, 3, [], [])
        s = n.add_edge(s, 2, 0)
        with self.assertRaises(ValueError):
            n.add_edge(s, 0, 2)
        self.assertEqual(n.inspect(n.remove_edge(s, 2, 0))["edges"], [])
        with self.assertRaises(ValueError):
            n.remove_edge(s, 1, 2)
        directed = n.create(True, 2, [], [[0, 1], [1, 0]])
        self.assertEqual(n.inspect(n.remove_edge(directed, 0, 1))["edges"], [[1, 0]])

    def test_path_and_components(self):
        s = n.create(True, 6, [5], [[0, 1], [1, 2], [2, 0], [2, 3]])
        self.assertEqual(n.shortest_path(s, 0, 3), [0, 1, 2, 3])
        self.assertIsNone(n.shortest_path(s, 3, 0))
        self.assertEqual(n.components(s), [[0, 1, 2, 3], [4]])
        self.assertEqual(n.strong_components(s), [[0, 1, 2], [3], [4]])
        self.assertIsNone(n.topological_order(s))
        for start, end in [(True, 1), (0, 5), (-1, 0)]:
            with self.assertRaises(ValueError):
                n.shortest_path(s, start, end)

    def test_degrees_and_summary(self):
        s = n.create(True, 4, [3], [[0, 1], [1, 0], [1, 2]])
        self.assertEqual(
            n.degrees(s),
            [
                {"node": 0, "in_degree": 1, "out_degree": 1},
                {"node": 1, "in_degree": 1, "out_degree": 2},
                {"node": 2, "in_degree": 1, "out_degree": 0},
            ],
        )
        self.assertEqual(n.summary(s)["density"], 0.5)
        self.assertIsNone(n.summary(n.create(False, 1, [], []))["density"])
        self.assertEqual(
            n.degrees(n.create(False, 3, [], [[0, 2]])),
            [
                {"node": 0, "degree": 1},
                {"node": 1, "degree": 0},
                {"node": 2, "degree": 1},
            ],
        )

    def test_topological_and_type(self):
        s = n.create(True, 5, [2], [[0, 4], [1, 4], [3, 4]])
        self.assertEqual(n.topological_order(s), [0, 1, 3, 4])
        u = n.create(False, 0, [], [])
        for method in [n.topological_order, n.strong_components]:
            with self.assertRaises(ValueError):
                method(u)
        self.assertEqual(n.components(u), [])

    def test_csv(self):
        s = n.create(False, 3, [1], [[2, 0]])
        nodes, edges = io.StringIO(), io.StringIO()
        n.write_nodes(s, nodes)
        n.write_edges(s, edges)
        self.assertEqual(nodes.getvalue(), "node,degree\n0,1\n2,1\n")
        self.assertEqual(edges.getvalue(), "source,target\n0,2\n")

    def test_cli(self):
        proc = subprocess.run(
            [sys.executable, "-m", "tools.experiment.network_snapshot", "create"],
            input=json.dumps(
                {"directed": True, "slots": 2, "removed": [], "edges": [[0, 1]]}
            ),
            capture_output=True,
            text=True,
            check=True,
        )
        snapshot = json.loads(proc.stdout)
        proc = subprocess.run(
            [sys.executable, "-m", "tools.experiment.network_snapshot", "topological"],
            input=json.dumps(snapshot),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout), [0, 1])

    def test_all_four_node_directed_graphs(self):
        edges = [(a, b) for a in range(4) for b in range(4) if a != b]
        for bits in range(1 << len(edges)):
            links = [list(e) for i, e in enumerate(edges) if bits & (1 << i)]
            s = n.create(True, 4, [], links)
            reachable = [
                [i == j or [i, j] in links for j in range(4)] for i in range(4)
            ]
            for k in range(4):
                for i in range(4):
                    for j in range(4):
                        reachable[i][j] |= reachable[i][k] and reachable[k][j]
            remaining = set(range(4))
            expected = []
            while remaining:
                i = min(remaining)
                group = [
                    j for j in sorted(remaining) if reachable[i][j] and reachable[j][i]
                ]
                expected.append(group)
                remaining.difference_update(group)
            self.assertEqual(n.strong_components(s), expected, bits)
            cyclic = any(len(group) > 1 for group in expected)
            order = n.topological_order(s)
            self.assertEqual(order is None, cyclic, bits)
            if order is not None:
                positions = {v: i for i, v in enumerate(order)}
                self.assertTrue(
                    all(positions[a] < positions[b] for a, b in links), bits
                )


if __name__ == "__main__":
    unittest.main()
