# Network interventions

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.network_interventions` creates new undirected snapshot
objects for counterfactual experiments. Original allocated slots and node IDs
are retained; removed nodes are recorded as removed, while isolation preserves
nodes and only deletes their incident edges. No function mutates its input.

Available Python functions and `apply` operations:

1. `remove_nodes`: remove specified live nodes and incident edges.
2. `isolate_nodes`: remove their incident edges but keep the nodes.
3. `remove_random_nodes`: remove a seeded random selection of nodes.
4. `sample_nodes`: retain a seeded random node sample and its induced edges.
5. `remove_high_degree`: remove nodes ranked by their original degree.
6. `remove_low_degree`: remove nodes with the lowest original degree.
7. `isolate_high_degree`: isolate high-degree nodes without removing them.
8. `remove_adaptive_high_degree`: recompute degrees after each removal.
9. `remove_below_degree`: remove nodes below a degree threshold.
10. `remove_above_degree`: remove nodes above a degree threshold.
11. `remove_isolates`: remove degree-zero nodes.
12. `largest_component`: keep the largest connected component.
13. `ego_network`: keep nodes within a specified number of hops.
14. `remove_random_edges`: remove a seeded random edge selection.
15. `sample_edges`: retain a seeded random edge sample and every live node.
16. `remove_incident_edges`: alias for `isolate_nodes`.
17. `remove_between_groups`: remove edges between two disjoint node sets.
18. `remove_within_group`: remove edges internal to a node set.
19. `add_clique`: add all missing edges among selected nodes.
20. `add_between_groups`: add all missing edges across disjoint node sets.
21. `connect_components`: connect component minimum IDs in a chain.
22. `add_random_edges`: add a seeded sample of currently missing edges.
23. `close_triangles`: add a seeded sample of missing edges that share a neighbor.

Degree ranking breaks ties by ascending node ID. For equal-sized largest
components, the one with the smallest node ID is retained. Degree thresholds
and triangle candidates are determined from the original input; only adaptive
high-degree removal recalculates after each deletion. Random operations sample
without replacement from sorted IDs or edges. Counts exceeding available
candidates are errors, and zero is allowed. Triangle closure chooses from pairs
that share a neighbor *before* any edges are added. A group operation allows an
empty group; two supplied groups must be disjoint. Removed IDs must never be
passed as live nodes.

```python
from tools.experiment import network_interventions as intervention
from tools.experiment import network_snapshot

quarantined = intervention.isolate_high_degree(snapshot, count=5)
print(network_snapshot.summary(quarantined))
receipt = intervention.record(snapshot, 'remove_random_edges',
                              {'count': 10, 'seed': 42})
checked = intervention.inspect_record(receipt)
```

`record` includes the source, operation, parameters, result, abmseed version,
Python implementation and version in a SHA-256 envelope. `inspect_record`
checks the digest and replays the operation under the same runtime. The digest
is not a signature, and package versions alone do not identify unversioned local
builds. Preserve the wheel or source revision with the record. The random stream
is not promised across Python versions. An intervention is a static graph
transformation; modeling its timing or effect on agent state remains the
simulation's responsibility.

The CLI reads one JSON request, for example:

```sh
# request.json contains snapshot, name, and parameters
python -m tools.experiment.network_interventions apply < request.json
python -m tools.experiment.network_interventions record < request.json > receipt.json
python -m tools.experiment.network_interventions inspect < receipt.json
```

Inputs are limited to 5,000 allocated slots and 100,000 edges. Candidate-pair,
clique, triangle, and adaptive operations enforce a 1,000,000-unit work bound;
these limits are not performance guarantees. Operations currently require
undirected unweighted simple snapshots. Changes are checked through the
existing snapshot schema and digest.
