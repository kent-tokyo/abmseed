# NetworkX analysis of abmseed snapshots

This optional repository experiment tool runs additional NetworkX algorithms on `network_snapshot` records. Install NetworkX separately. PageRank and HITS also need SciPy. It is not included in the published abmseed wheel. The adapter was tested with NetworkX 3.6.1 and SciPy 1.17.1.

```python
from tools.experiment import network_snapshot as ns, networkx_research as research

snapshot = ns.create(False, 4, [], [[0, 1], [1, 2], [2, 3]])
assert research.edge_connectivity(snapshot) == 1
assert len(research.minimum_edge_cut(snapshot)) == 1
```

The 20 functions are:

| Function | Result and graph requirements |
| --- | --- |
| `pagerank` | PageRank scores, directed or undirected; SciPy required |
| `hits` | Hub and authority scores, at least one edge; SciPy required |
| `eigenvector_centrality` | Power-iteration eigenvector centrality |
| `katz_centrality` | Katz scores with α = 0.5 / max(1, node count) and β = 1 |
| `load_centrality` | Normalized load centrality, at most 100 live nodes |
| `voterank` | Up to the requested number of influential nodes |
| `local_reaching` | Reachable fraction for a live node in a directed graph |
| `global_reaching` | Global reaching centrality for a directed graph of 2–100 nodes |
| `k_truss` | Undirected k-truss snapshot with original live IDs retained |
| `maximal_cliques` | Maximal undirected cliques; at most 30 nodes and 10,000 output cliques |
| `clique_memberships` | Number of maximal cliques containing each node |
| `greedy_communities` | Greedy modularity communities for an undirected graph with edges |
| `label_propagation` | Seeded asynchronous label-propagation communities |
| `louvain` | Seeded Louvain communities for an undirected graph with edges |
| `edge_connectivity` | Minimum number of edges needed to disconnect a connected undirected graph |
| `node_connectivity` | Minimum number of nodes needed to disconnect a connected undirected graph |
| `minimum_edge_cut` | One global minimum edge cut for a connected undirected graph |
| `minimum_node_cut` | One global minimum node cut for a connected undirected graph |
| `dominating_set` | Greedy approximate dominating set, without a minimality guarantee |
| `biconnected_components` | Biconnected undirected components; isolates do not appear |

All input snapshots must contain at least one live node and are limited to 500 live nodes and 5,000 edges. Load centrality, global reaching and cut/connectivity calculations have a 100-node limit. Connectivity and cuts require at least two connected live nodes. A clique may overlap another clique or biconnected component. Community results partition the live nodes, including isolates. Minimum cuts can have multiple valid answers; the adapter returns the NetworkX-selected cut. Numerical algorithms may fail to converge or be non-unique, particularly on disconnected or symmetric graphs.

Community seeds are explicit unsigned 32-bit integers. Record the NetworkX, SciPy and Python versions when comparing runs; floating-point results and algorithms can change across versions. Nodes and components are returned in sorted order. The input is never changed. `k_truss` returns a new snapshot preserving live node IDs and removed slots, including nodes with no retained edges.

Run `python -m unittest discover -s tests/experiment -p test_networkx_research.py` with NetworkX and SciPy for the numerical tests. When optional dependencies are missing, dependency-requiring tests skip and snapshot contract tests still run.
