# Network topology generators

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.network_generators` generates undirected, unweighted, simple
network snapshots compatible with the existing network snapshot and analysis
tools. Nodes receive consecutive IDs starting at zero. The module provides 23
separately callable generators:

1. `empty(n)` — isolated nodes.
2. `path(n)` — a linear path.
3. `cycle(n)` — a ring, with at least three nodes.
4. `complete(n)` — all possible edges.
5. `star(leaves)` — one hub and its leaves.
6. `wheel(n)` — a hub and a cycle of `n - 1` rim nodes.
7. `complete_bipartite(left, right)` — all edges between two partitions.
8. `complete_multipartite(sizes)` — all edges between nonempty partitions.
9. `grid(rows, columns)` — rectangular open-boundary lattice.
10. `toroidal_grid(rows, columns)` — periodic lattice, each dimension at least three.
11. `ladder(rungs)` — two paths joined at each rung.
12. `circular_ladder(rungs)` — two rings joined at each rung.
13. `balanced_tree(branching, height)` — rooted complete tree by depth.
14. `binary_tree(height)` — the branching-two case.
15. `ring_lattice(n, degree)` — even-degree nearest-neighbor ring.
16. `hypercube(dimension)` — binary-coordinate hypercube.
17. `barbell(clique_size, bridge_nodes)` — two cliques with a connecting path.
18. `lollipop(clique_size, tail_nodes)` — clique followed by a path.
19. `windmill(cliques, clique_size)` — cliques sharing one hub.
20. `friendship(triangles)` — triangular windmill.
21. `erdos_renyi(n, probability, seed)` — independent edge probability G(n,p).
22. `fixed_edges(n, edges, seed)` — uniformly choose a fixed number of pairs.
23. `small_world(n, degree, probability, seed)` — ring-lattice edge rewiring.

`bridge_nodes` counts intermediate nodes between the cliques; zero joins the
cliques by one edge. `tail_nodes` counts vertices outside the clique. Tree
height is the number of edges from root to leaf. Ring degree must be even and
strictly smaller than `n`. Small-world rewiring visits original clockwise
lattice edges in node/offset order, preserves the number of edges, avoids
self-loops and duplicates, and leaves an edge unchanged when no alternative
endpoint exists. It does not preserve every node degree or guarantee a
connected graph. Random generators use `random.Random`; changing seed changes
the random stream, though distinct seeds can produce the same graph.

```python
from tools.experiment import network_generators as generators
from tools.experiment import network_snapshot

snapshot = generators.small_world(n=100, degree=4, probability=0.1, seed=42)
print(network_snapshot.summary(snapshot))
record = generators.record('small_world', {'n': 100, 'degree': 4,
                                          'probability': 0.1, 'seed': 42})
checked = generators.inspect_record(record)
```

`record` wraps the parameters, snapshot, abmseed version, Python implementation
and version in a SHA-256 envelope. `inspect_record` verifies the digest and
replays the generator under the same runtime. A digest detects changes but is
not a signature; a package version does not identify an unversioned local build.
Preserve the source revision or wheel separately. Random streams are not
promised to match across Python versions. The snapshot alone does not retain
the generator's seed; save the record when provenance matters.

For CLI use, `python -m tools.experiment.network_generators generate` reads
`{"name":"path","parameters":{"n":5}}` from stdin and emits a snapshot.
`record` takes the same request and emits a replay record; `inspect` reads that
record and verifies it.

To bound resource use, generators allow at most 10,000 nodes and 250,000 edges.
Random pair sampling permits at most 1,000,000 possible pairs and materializes
the pair list. Small-world rewiring limits `n² * degree / 2` to 10,000,000.
These are safety limits, not performance guarantees. Other functions and model
simulations may have tighter limits.
