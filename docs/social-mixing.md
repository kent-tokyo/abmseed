# Group mixing in social networks

`abmseed.mixing.Mixing` provides descriptive statistics for categorical agent
attributes, such as strategy, income band, or community. It snapshots an existing
`Graph` or `DirectedGraph`, or accepts node labels and edges directly. It is
implemented in Python and has no additional dependencies. It is intended for
analysis of bounded snapshots, not for the simulation's per-step hot loop.

```python
from abmseed import Graph
from abmseed.mixing import Mixing

graph = Graph()
for _ in range(4):
    graph.add_node()
for edge in [(0, 1), (1, 2), (2, 3)]:
    graph.add_edge(*edge)
mix = Mixing.from_graph(graph, ['cooperate', 'cooperate', 'defect', 'defect'])
print(mix.within_fraction())        # 2/3
print(mix.exposure('cooperate'))   # {'cooperate': 2/3, 'defect': 1/3}
print(mix.nominal_assortativity()) # 1/3
print(mix.group_average_same_neighbor_fraction('cooperate'))
```

Node IDs are list positions. Use `None` for removed IDs and assign a nonempty
string to every live node. Labels support Unicode. The edge-list constructor
accepts `Mixing(labels, edges, directed=False)` and rejects self-loops, duplicate
edges and edges to removed IDs. The graph constructor checks live IDs and copies
the edges, so later graph changes cannot alter the analysis. The limits are
10,000 allocated IDs, 100,000 edges and 100 groups. Results are deterministic,
and returned dictionaries, lists and snapshots are independent copies.

## Measures and conventions

- `nodes`, `groups`, `group_counts` and `edge_count` describe the snapshot.
- `mixing_counts` is source by target. Directed edges contribute once;
  undirected edges contribute in both directions, including two entries on
  the diagonal for each within-group edge. `mixing_proportions`,
  `outgoing_shares` and `incoming_shares` divide by the matrix total.
- `within_edges`, `between_edges`, `within_fraction`, `between_fraction` and
  `ei_index` count each undirected edge once. E-I is (external - internal) /
  total. `group_ei`, `group_internal_edges` and `group_external_edges` use
  edges incident to that group; for directed graphs they use outgoing arcs.
- `exposure` is a row-normalized matrix. `group_internal_density` divides by
  the number of possible distinct-node internal edges; `group_external_density`
  divides by the product of the two group sizes. Direction matters for arcs.
- `group_out_volume` and `group_in_volume` are sums of out- and in-degrees.
  They coincide with degree volume for undirected graphs. `node_internal_degree`,
  `node_external_degree` and `node_same_neighbor_fraction` accept `out`, `in`
  or `total`; directed `total` counts reciprocal arcs twice. The group average
  excludes nodes with zero relevant degree and reports both `eligible` and
  `isolated` counts. Undirected direction options are equivalent.
- `expected_within_fraction` is the sum of products of the source and target
  degree marginals. `nominal_assortativity` is (observed - expected) /
  (1 - expected). `modularity` is observed - expected, for this partition and
  resolution 1. Both support directed networks. These are descriptive, not
  causal or statistical significance tests.
- `group_representation` uses the proportion of live nodes. `coleman_homophily`
  is (group's outgoing within-group exposure - group representation) /
  (1 - group representation). This uses the full population proportion,
  including the focal node; it is not a finite-population null model.
- `snapshot` returns a JSON-compatible copy. `to_csv` exports the complete
  oriented count matrix; labels that spreadsheet applications might interpret
  as formulas receive a leading apostrophe, so CSV labels may differ from the
  originals. Use `snapshot` for an exact round trip.

Undefined ratios return `None`: for example, no edges, zero degree, a group
with fewer than two nodes for internal density, or a zero assortativity
normalizer. Unknown nodes/groups and unsupported directions raise `ValueError`.
No randomness is used. To compare scenarios, construct one snapshot per scenario
with the same label definitions and explicitly report direction and population.
