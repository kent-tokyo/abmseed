# Network snapshots and analysis

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.network_snapshot` stores a directed or undirected simple graph as a deterministic JSON envelope. It requires an installed `abmseed` Python package and is run from the repository root. This tool reconstructs a native graph for each analysis; it is intended for portable research artifacts, not repeated high-frequency updates of large graphs.

```sh
printf '%s\n' '{"directed":true,"slots":4,"removed":[],"edges":[[0,1],[1,2],[0,3]]}' |
  python -m tools.experiment.network_snapshot create > network.json
python -m tools.experiment.network_snapshot summary < network.json
python -m tools.experiment.network_snapshot strong < network.json
python -m tools.experiment.network_snapshot topological < network.json
python -m tools.experiment.network_snapshot nodes-csv < network.json > nodes.csv
python -m tools.experiment.network_snapshot edges-csv < network.json > edges.csv
```

`slots` counts all IDs ever allocated, starting at zero. `removed` contains deleted IDs, which are never reused. Edges use live IDs; self edges and duplicate edges are rejected. Undirected edges are stored in ascending endpoint order, and edges and removed IDs are sorted. Isolated nodes and empty graphs are preserved.

The envelope records the installed engine version and a SHA-256 digest of the canonical JSON payload. Inspection rejects altered data, incompatible engine versions, and noncanonical snapshots. The digest detects accidental changes; it is not a signature and does not prove provenance. Snapshots store graph topology, not arbitrary node or edge attributes. Reconstructing a graph requires memory and time proportional to its allocated slots and edges, including deleted slots.

Python callers can use `create`, `inspect`, `add_node`, `remove_node`, `add_edge`, `remove_edge`, `shortest_path`, `components`, `strong_components`, `topological_order`, `degrees`, `summary`, `write_nodes`, and `write_edges`. Mutation functions return new snapshots. `add_node` returns an object containing both the allocated `node` and the new `snapshot`. Removing a node removes its incident edges. `components` returns connected components for undirected graphs and weakly connected components for directed graphs. Strong components and topological ordering require directed graphs; a cyclic graph has no topological order (`null` in JSON). Density is `null` when fewer than two nodes remain.

The command-line equivalents accept JSON on stdin. `inspect`, `add-node`, `components`, `degrees`, `topological`, `strong`, `summary`, `nodes-csv`, and `edges-csv` accept the snapshot directly. `remove-node` accepts `{"snapshot": ..., "node": 1}`; `add-edge` and `remove-edge` accept `{"snapshot": ..., "source": 0, "target": 1}`; `path` accepts `{"snapshot": ..., "start": 0, "end": 1}`. Commands emit JSON except for the two CSV exports.
