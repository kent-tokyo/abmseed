# Network distance, centrality, and partition metrics

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.network_metrics` analyzes existing topology snapshots. It
checks the snapshot digest, format and installed engine version through the
existing snapshot reader. Functions operate on unweighted simple graphs and
return stable live node IDs in ascending order. The following 23 independent
operations are available as Python functions and CLI commands:

1. `eccentricities`: greatest outgoing hop distance for each node.
2. `radius`: minimum eccentricity.
3. `diameter`: maximum eccentricity.
4. `center`: nodes with minimum eccentricity.
5. `periphery`: nodes with maximum eccentricity.
6. `average-shortest-path`: mean distance across ordered node pairs.
7. `global-efficiency`: mean reciprocal distance across ordered pairs.
8. `closeness`: normalized reachable-node closeness.
9. `harmonic-closeness`: normalized sum of reciprocal distances.
10. `betweenness`: unnormalized node betweenness.
11. `edge-betweenness`: unnormalized edge betweenness.
12. `degree-centrality`: degree divided by the number of other live nodes.
13. `degree-histogram`: counts of nodes by degree.
14. `degree-assortativity`: Pearson correlation of degrees at edge ends.
15. `transitivity`: closed triples divided by all connected triples.
16. `cut-size`: count edges crossing a node subset and its complement.
17. `conductance`: cut size divided by the smaller side's degree volume.
18. `modularity`: unweighted partition modularity at resolution one.
19. `common-neighbors`: sorted shared neighbors of two nodes.
20. `jaccard`: shared-neighbor count divided by neighbor-union count.
21. `adamic-adar`: sum of inverse log degrees of shared neighbors.
22. `resource-allocation`: sum of inverse degrees of shared neighbors.
23. `preferential-attachment`: product of the two node degrees.

The first 13 operations support directed and undirected graphs. Directed
closeness and degree operations accept `direction='out'` (default) or `'in'`;
incoming closeness follows reversed edges. Directed eccentricity uses outgoing
paths and betweenness counts ordered source/target pairs. Undirected
betweenness counts unordered pairs and does not apply a normalization factor.
The remaining operations require undirected graphs.

A node's eccentricity is `null` unless it reaches every live node. Radius,
diameter, center, periphery, and average shortest path are `null` for a
disconnected graph (or one that is not strongly connected). Radius and diameter
of a single node are zero; mean pair distance is undefined for fewer than two
nodes. Global efficiency counts unreachable ordered pairs as zero. Closeness
uses `(reachable/(n-1)) * (reachable/sum(distances))`; harmonic closeness
uses `sum(1/d)/(n-1)`. Isolated or singleton nodes have centrality zero.

Assortativity is `null` for no edges or constant endpoint degrees; transitivity
is `null` when there are no connected triples; Jaccard is `null` for two empty
neighbor sets. A cut subset must be nonempty, contain distinct live nodes, and
leave a nonempty complement. Conductance is `null` when either side has zero
volume. A modularity partition must contain nonempty disjoint groups covering
all live nodes; modularity is `null` when the graph has no edges. Pair metrics
require distinct live nodes. Removed IDs are not part of the graph.

Example:

```python
from tools.experiment import network_metrics as metrics

print(metrics.betweenness(snapshot))
print(metrics.conductance(snapshot, [0, 1]))
print(metrics.common_neighbors(snapshot, 0, 2))
```

CLI requests are objects with `snapshot` and any function arguments. For
example, `python -m tools.experiment.network_metrics jaccard < request.json`
reads `{"snapshot": <snapshot>, "a": 0, "b": 2}`. For modularity use
`groups`, for cut and conductance use `nodes`, and for directional metrics use
`direction`. JSON output uses `null` for undefined results.

Distance metrics run a breadth-first traversal from each node; Brandes node and
edge betweenness are O(V(V+E)) in time. Subset and partition operations scan
the input edges. Python adjacency sets and traversal data require memory
proportional to the input graph; all-pairs distance metrics additionally retain
O(V²) distances. These tools are intended for small to moderate snapshots, not
as a benchmarked large-graph engine. Snapshot integrity is a digest check, not
proof of authorship.
