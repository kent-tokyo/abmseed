# Network snapshot analysis

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.network_analysis` adds deterministic operations to the topology snapshots described in [network-snapshot-guide.md](network-snapshot-guide.md). It requires an installed `abmseed` package. Each operation checks the snapshot digest, schema and engine version. The digest detects changes; it does not authenticate the snapshot.

Python functions provide 20 operations:

1. `transpose`: reverse directed edges (an undirected snapshot is unchanged).
2. `induced`: keep selected live nodes and edges between them.
3. `union`: combine edges from two compatible snapshots.
4. `intersection`: keep edges present in both snapshots.
5. `difference`: remove edges present in the second snapshot.
6. `reachable`: list nodes reachable from a source.
7. `ancestors`: list nodes that can reach a target.
8. `distances`: report shortest hop distances from a source.
9. `shortest_path_counts`: count shortest paths from a source.
10. `bipartition`: find a two-color partition of an undirected graph, or return null.
11. `greedy_coloring`: color an undirected graph in ascending node order.
12. `triangles`: count triangles incident to each node.
13. `local_clustering`: compute each node's clustering coefficient.
14. `average_clustering`: average local coefficients, or return null for an empty graph.
15. `articulation_points`: identify vertices whose deletion increases component count.
16. `bridges`: identify edges whose deletion increases component count.
17. `core_numbers`: compute undirected core numbers.
18. `k_core`: return the induced subgraph whose core number is at least k.
19. `topological_generations`: group DAG nodes into parallelizable generations, or return null on a cycle.
20. `transitive_reduction`: remove redundant edges while preserving DAG reachability.

Set operations require identical direction, allocated slots and removed IDs. Transformations return new snapshots and retain IDs; induced subgraphs mark excluded nodes as removed. Traversal includes the source or target itself. Distances for unreachable nodes are null; shortest-path counts for unreachable nodes are zero and the source has one length-zero path. Isolated or degree-one vertices have clustering coefficient zero. Greedy coloring is deterministic and is not guaranteed to use the minimum number of colors. Bipartition, coloring, triangles, clustering, articulation, bridges, and cores require undirected graphs. Generations and reduction require directed graphs, and reduction rejects cycles.

The CLI reads JSON from stdin and writes JSON to stdout:

```sh
python -m tools.experiment.network_analysis bridges < network.json
python -m tools.experiment.network_analysis generations < directed-network.json
# {"snapshot": <snapshot>, "node": 0}
python -m tools.experiment.network_analysis distances < distance-request.json
# {"snapshot": <snapshot>, "nodes": [0, 2]}
python -m tools.experiment.network_analysis induced < subgraph-request.json
# {"left": <snapshot>, "right": <snapshot>}
python -m tools.experiment.network_analysis union < union-request.json
# {"snapshot": <snapshot>, "k": 2}
python -m tools.experiment.network_analysis k-core < core-request.json
```

Other command names are `transpose`, `intersection`, `difference`, `reachable`, `ancestors`, `path-counts`, `bipartition`, `coloring`, `triangles`, `clustering`, `average-clustering`, `articulation`, `cores`, and `reduction`.

The implementation builds Python adjacency sets from the snapshot. Articulation points, bridges, core numbers, and transitive reduction use straightforward repeated scans and are intended for small or moderate graphs, not performance-critical large-scale analysis. All node slots, including removed ones, contribute to reconstruction cost. Snapshots store topology only; these are unweighted simple-graph operations.
