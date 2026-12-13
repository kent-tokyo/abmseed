# Interventions on directed networks

These repository experiment functions operate on validated directed `network_snapshot` records. An arc `(a, b)` points from source `a` to target `b`. Every function returns a new snapshot, preserves node IDs and leaves the original unchanged. Removed nodes remain removed. The functions do not run a simulation or infer causal effects.

```python
from tools.experiment import network_snapshot as ns, directed_interventions as intervention

graph = ns.create(True, 3, [], [[0, 1], [1, 2]])
closed = intervention.suppress_outgoing(graph, [1])
assert ns.shortest_path(closed, 0, 2) is None
assert ns.shortest_path(graph, 0, 2) == [0, 1, 2]
```

| Function | Intervention |
| --- | --- |
| `remove_nodes` | Remove selected live nodes and incident arcs |
| `isolate_nodes` | Retain selected nodes and remove all incident arcs |
| `suppress_incoming` | Remove arcs whose target is selected |
| `suppress_outgoing` | Remove arcs whose source is selected |
| `suppress_between` | Remove arcs from one group to another |
| `suppress_within` | Remove arcs with both endpoints in a selected group |
| `add_between` | Add all missing arcs from one group to another |
| `reciprocate` | Add a reverse arc for every existing arc |
| `keep_reciprocal` | Keep only arcs whose reverse exists |
| `drop_reciprocal` | Remove arcs whose reverse exists |
| `reverse_selected` | Reverse explicitly selected arcs |
| `reverse_within` | Reverse all arcs within a selected group |
| `remove_arcs` | Remove explicitly selected arcs |
| `add_arcs` | Add explicitly selected arcs |
| `remove_random_nodes` | Remove a seeded sample of live nodes |
| `remove_random_arcs` | Remove a seeded sample of arcs |
| `remove_high_in_degree` | Remove nodes ranked by incoming degree |
| `remove_high_out_degree` | Remove nodes ranked by outgoing degree |
| `isolate_high_in_degree` | Isolate nodes ranked by incoming degree |
| `isolate_high_out_degree` | Isolate nodes ranked by outgoing degree |

Source and target groups must be disjoint. Adding an existing arc or removing an absent arc raises `ValueError`. Reversing an arc fails if the reverse exists and is not also selected, rather than silently merging two arcs. Degree ties are resolved by lower node ID. Random sampling sorts its population before using Python's seeded `random.Random`. Record the seed and Python implementation and version separately; the output snapshot records the realized topology, but not the intervention settings.

Inputs are limited to 5,000 allocated IDs and 100,000 arcs. Adding group-to-group arcs is limited to one million candidate pairs, and results exceeding 100,000 arcs fail without altering the input. This is a Python repository tool and is not included in the current published wheel.

Run `python -m unittest discover -s tests/experiment -p test_directed_interventions.py` from the repository root.
