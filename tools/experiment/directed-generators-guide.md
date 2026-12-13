# Directed network generators

These repository experiment functions generate directed `network_snapshot` records, compatible with existing graph traversal and analysis tools. They are Python tools and are not included in the current published wheel. Node IDs are stable integers starting at zero. All graphs exclude self-loops and duplicate arcs.

```python
from tools.experiment import directed_generators as g, network_snapshot as ns

supply_chain = g.out_tree(branching=2, height=2)
assert ns.shortest_path(supply_chain, 0, 6) == [0, 2, 6]
assert ns.shortest_path(supply_chain, 6, 0) is None
```

| Generator | Arc structure |
| --- | --- |
| `path(n)` | Increasing IDs |
| `bidirectional_path(n)` | Path with both arc directions |
| `cycle(n)` | Increasing IDs with a closing arc; n ≥ 2 |
| `bidirectional_cycle(n)` | Cycle with both directions; n ≥ 3 |
| `out_star(leaves)` | Center 0 to leaves |
| `in_star(leaves)` | Leaves to center 0 |
| `bidirectional_star(leaves)` | Both directions between center and leaves |
| `complete(n)` | Both directions for every distinct pair |
| `transitive_tournament(n)` | Every increasing-ID pair |
| `out_bipartite(left, right)` | Every arc from left partition to right |
| `in_bipartite(left, right)` | Every arc from right partition to left |
| `bidirectional_bipartite(left, right)` | Both directions across partitions |
| `out_tree(branching, height)` | Root-to-child balanced tree |
| `in_tree(branching, height)` | Child-to-root balanced tree |
| `bidirectional_tree(branching, height)` | Both directions on each tree edge |
| `grid(rows, columns)` | Arcs right and down; row-major node IDs |
| `toroidal_grid(rows, columns)` | Right and down with periodic wrapping; each dimension ≥ 2 |
| `circulant(n, offsets)` | Each node points to `(node + offset) % n` for each distinct nonzero offset |
| `erdos_renyi(n, probability, seed)` | Independent Bernoulli draws for ordered distinct pairs |
| `random_dag(n, probability, seed)` | Independent Bernoulli draws for increasing-ID pairs |

Trees have one root at height zero, and branching must be at least one. Random DAGs always follow the fixed node-ID ordering; they are not uniform draws over all labeled DAGs. Random generators use Python `random.Random`. Record the seed, Python implementation, and Python version separately; those values are not stored in the snapshot. The snapshot includes the realized edges and is sufficient to replay the graph itself.

Limits are 10,000 nodes and 250,000 arcs. Random generation also permits at most one million candidate pairs. Requests exceeding limits fail instead of returning truncated graphs. Run `python -m unittest discover -s tests/experiment -p test_directed_generators.py` from the repository root.
