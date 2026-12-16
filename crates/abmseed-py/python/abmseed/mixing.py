"""Descriptive group mixing in a static, simple social network.

See ``docs/social-mixing.md`` for conventions, undefined values and examples.
"""
from __future__ import annotations

import csv
import io
from fractions import Fraction
from typing import Literal, Sequence

Direction = Literal['out', 'in', 'total']


class Mixing:
    """Snapshot of node labels and edges; ``None`` marks a removed node ID.

    Self-loops and parallel edges are rejected. Directed edges are ordered.
    Changes to the input or source graph do not change this snapshot.
    """

    def __init__(self, labels: Sequence[str | None], edges: Sequence[tuple[int, int]], *, directed: bool = False) -> None:
        if not isinstance(directed, bool):
            raise ValueError('directed must be a boolean')
        if len(labels) > 10000 or len(edges) > 100000:
            raise ValueError('network exceeds the snapshot limits')
        self._labels = tuple(labels)
        for label in self._labels:
            if label is not None:
                if not isinstance(label, str) or not label or len(label) > 128:
                    raise ValueError('labels must be nonempty strings of at most 128 characters or None')
                try:
                    label.encode('utf-8')
                except UnicodeEncodeError as exc:
                    raise ValueError('labels must be valid Unicode') from exc
        self._groups = tuple(sorted({x for x in self._labels if x is not None}))
        if len(self._groups) > 100:
            raise ValueError('at most 100 groups are supported')
        self._directed = directed
        normalized = set()
        for edge in edges:
            if len(edge) != 2:
                raise ValueError('each edge must have two node IDs')
            a, b = edge
            if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 or x >= len(self._labels) or self._labels[x] is None for x in (a, b)):
                raise ValueError('edge endpoints must be live node IDs')
            if a == b:
                raise ValueError('self-loops are not supported')
            pair = (a, b) if directed or a < b else (b, a)
            if pair in normalized:
                raise ValueError('duplicate edge')
            normalized.add(pair)
        self._edges = tuple(sorted(normalized))
        self._matrix = {a: {b: 0 for b in self._groups} for a in self._groups}
        self._out: list[list[int]] = [[] for _ in labels]
        self._in: list[list[int]] = [[] for _ in labels]
        for a, b in self._edges:
            ga, gb = self._labels[a], self._labels[b]
            self._matrix[ga][gb] += 1  # type: ignore[index]
            self._out[a].append(b)
            self._in[b].append(a)
            if not directed:
                self._matrix[gb][ga] += 1  # type: ignore[index]
                self._out[b].append(a)
                self._in[a].append(b)

    @property
    def directed(self) -> bool:
        return self._directed

    @classmethod
    def from_graph(cls, graph: object, labels: Sequence[str | None]) -> Mixing:
        """Copy an abmseed Graph or DirectedGraph, preserving removed IDs."""
        from abmseed import DirectedGraph, Graph
        if not isinstance(graph, (Graph, DirectedGraph)):
            raise TypeError('expected an abmseed Graph or DirectedGraph')
        if len(labels) > 10000 or graph.edge_count > 100000:
            raise ValueError('network exceeds the snapshot limits')
        if sum(label is not None for label in labels) != graph.node_count:
            raise ValueError('labels must cover exactly the live graph nodes')
        directed = isinstance(graph, DirectedGraph)
        edges = []
        for node, label in enumerate(labels):
            try:
                neighbors = graph.successors(node) if directed else graph.neighbors(node)
            except ValueError:
                if label is not None:
                    raise ValueError('label supplied for a removed node') from None
                continue
            if label is None:
                raise ValueError('label missing for a live node')
            edges.extend((node, other) for other in neighbors if directed or node < other)
        if len(edges) != graph.edge_count:
            raise ValueError('graph changed or labels do not cover all nodes')
        return cls(labels, edges, directed=directed)

    def nodes(self) -> list[int]:
        return [i for i, label in enumerate(self._labels) if label is not None]

    def groups(self) -> list[str]:
        return list(self._groups)

    def group_counts(self) -> dict[str, int]:
        return {g: self._labels.count(g) for g in self._groups}

    def edge_count(self) -> int:
        return len(self._edges)

    def mixing_counts(self) -> dict[str, dict[str, int]]:
        return {g: row.copy() for g, row in self._matrix.items()}

    def mixing_proportions(self) -> dict[str, dict[str, float]] | None:
        total = self._total()
        return {g: {h: n / total for h, n in row.items()} for g, row in self._matrix.items()} if total else None

    def outgoing_shares(self) -> dict[str, float] | None:
        total = self._total()
        return {g: self._row(g) / total for g in self._groups} if total else None

    def incoming_shares(self) -> dict[str, float] | None:
        total = self._total()
        return {g: self._col(g) / total for g in self._groups} if total else None

    def within_edges(self) -> int:
        return sum(self.group_internal_edges(g) for g in self._groups)

    def between_edges(self) -> int:
        return self.edge_count() - self.within_edges()

    def within_fraction(self) -> float | None:
        return self.within_edges() / self.edge_count() if self._edges else None

    def between_fraction(self) -> float | None:
        return self.between_edges() / self.edge_count() if self._edges else None

    def expected_within_fraction(self) -> float | None:
        total = self._total()
        return float(Fraction(self._expected_numerator(), total * total)) if total else None

    def nominal_assortativity(self) -> float | None:
        total = self._total()
        expected = self._expected_numerator()
        denominator = total * total - expected
        if not total or not denominator:
            return None
        return float(Fraction(self._diagonal() * total - expected, denominator))

    def modularity(self) -> float | None:
        total = self._total()
        return float(Fraction(self._diagonal() * total - self._expected_numerator(), total * total)) if total else None

    def ei_index(self) -> float | None:
        return (self.between_edges() - self.within_edges()) / self.edge_count() if self._edges else None

    def group_ei(self, group: str) -> float | None:
        inside, outside = self.group_internal_edges(group), self.group_external_edges(group)
        return (outside - inside) / (outside + inside) if inside + outside else None

    def exposure(self, group: str) -> dict[str, float] | None:
        self._check_group(group)
        total = self._row(group)
        return {g: n / total for g, n in self._matrix[group].items()} if total else None

    def group_internal_edges(self, group: str) -> int:
        self._check_group(group)
        return self._matrix[group][group] // (1 if self.directed else 2)

    def group_external_edges(self, group: str) -> int:
        self._check_group(group)
        return self._row(group) - self._matrix[group][group]

    def group_internal_density(self, group: str) -> float | None:
        self._check_group(group)
        n = self._labels.count(group)
        possible = n * (n - 1) // (1 if self.directed else 2)
        return self.group_internal_edges(group) / possible if possible else None

    def group_external_density(self, source: str, target: str) -> float:
        self._check_group(source)
        self._check_group(target)
        if source == target:
            raise ValueError('source and target must be different groups')
        return self._matrix[source][target] / (self._labels.count(source) * self._labels.count(target))

    def group_out_volume(self, group: str) -> int:
        self._check_group(group)
        return self._row(group)

    def group_in_volume(self, group: str) -> int:
        self._check_group(group)
        return self._col(group)

    def node_internal_degree(self, node: int, direction: Direction = 'out') -> int:
        return sum(self._labels[n] == self._labels[node] for n in self._neighbors(node, direction))

    def node_external_degree(self, node: int, direction: Direction = 'out') -> int:
        return sum(self._labels[n] != self._labels[node] for n in self._neighbors(node, direction))

    def node_same_neighbor_fraction(self, node: int, direction: Direction = 'out') -> float | None:
        neighbors = self._neighbors(node, direction)
        return sum(self._labels[n] == self._labels[node] for n in neighbors) / len(neighbors) if neighbors else None

    def group_average_same_neighbor_fraction(self, group: str, direction: Direction = 'out') -> dict[str, float | int | None]:
        self._check_group(group)
        values = [self.node_same_neighbor_fraction(i, direction) for i, label in enumerate(self._labels) if label == group]
        eligible = [v for v in values if v is not None]
        return {'mean': sum(eligible) / len(eligible) if eligible else None, 'eligible': len(eligible), 'isolated': len(values) - len(eligible)}

    def group_representation(self, group: str) -> float:
        self._check_group(group)
        return self._labels.count(group) / len(self.nodes())

    def coleman_homophily(self, group: str) -> float | None:
        self._check_group(group)
        total = self._row(group)
        population = len(self.nodes())
        count = self._labels.count(group)
        denominator = total * (population - count)
        return float(Fraction(self._matrix[group][group] * population - count * total, denominator)) if denominator else None

    def snapshot(self) -> dict[str, object]:
        return {'directed': self.directed, 'labels': list(self._labels), 'edges': [list(edge) for edge in self._edges]}

    def to_csv(self) -> str:
        """Export the oriented mixing matrix; protect spreadsheet formula cells."""
        output = io.StringIO(newline='')
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(['source_group', 'target_group', 'count'])
        def safe(label: str) -> str:
            return "'" + label if label.lstrip().startswith(('=', '+', '-', '@')) or label.startswith(('\t', '\r', '\n')) else label
        for a in self._groups:
            for b in self._groups:
                writer.writerow([safe(a), safe(b), self._matrix[a][b]])
        return output.getvalue()

    def _total(self) -> int:
        return len(self._edges) * (1 if self.directed else 2)

    def _row(self, group: str) -> int:
        return sum(self._matrix[group].values())

    def _col(self, group: str) -> int:
        return sum(self._matrix[g][group] for g in self._groups)

    def _diagonal(self) -> int:
        return sum(self._matrix[g][g] for g in self._groups)

    def _expected_numerator(self) -> int:
        return sum(self._row(g) * self._col(g) for g in self._groups)

    def _check_group(self, group: str) -> None:
        if group not in self._matrix:
            raise ValueError('unknown group')

    def _neighbors(self, node: int, direction: Direction) -> list[int]:
        if isinstance(node, bool) or not isinstance(node, int) or node < 0 or node >= len(self._labels) or self._labels[node] is None:
            raise ValueError('unknown node')
        if direction not in ('out', 'in', 'total'):
            raise ValueError('direction must be out, in or total')
        if not self.directed or direction == 'out':
            return self._out[node]
        if direction == 'in':
            return self._in[node]
        return self._out[node] + self._in[node]
