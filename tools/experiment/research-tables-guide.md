# Export experiment records to research tables

This repository tool exports five validated record views to CSV text, pandas, Polars or PyArrow. It therefore supports 20 view-and-format combinations. pandas, Polars and PyArrow are optional independent dependencies. The adapters were tested with pandas 3.0.5, Polars 1.44.2 and PyArrow 24.0.0. This tool is not included in the current published abmseed wheel.

```python
from tools.experiment import network_snapshot, research_tables

record = network_snapshot.create(True, 4, [1], [[0, 2], [2, 3]])
edges = research_tables.to_arrow(record, 'network_edges')
nodes = research_tables.to_pandas(record, 'network_nodes')
```

| View | Input | Rows |
| --- | --- | --- |
| `network_nodes` | Network snapshot | One row per allocated ID, including removed IDs as `active = false` |
| `network_edges` | Network snapshot | One row per directed arc or canonical undirected edge |
| `design_points` | Latin hypercube design | One row per sample and parameter, with its bounds |
| `custom_metrics` | Custom-model batch | One row per candidate, seed, tick and metric |
| `paired_metrics` | Paired metric series | One row per seed, tick and metric, with baseline, treatment and treatment-minus-baseline difference |

Use `to_csv(record, view)` for CSV text, `to_pandas(record, view)` for a pandas DataFrame, `to_polars(record, view)` for a Polars DataFrame, or `to_arrow(record, view)` for a PyArrow Table. `rows(record, view)` returns the underlying detached Python dictionaries. Each function validates the source through its existing record validator before exporting. Digest validation detects changes but is not a signature or proof of experimental validity.

Seed and tick identifiers are retained as decimal strings, preserving unsigned 64-bit values without floating-point rounding. Parse these CSV columns as strings when importing. Numeric missing values remain null in pandas, Polars and Arrow and become empty CSV cells. CSV text is not sanitized for spreadsheet formula execution; treat untrusted labels appropriately when opening it in spreadsheet software. Explicit schemas preserve column types even for empty tables. Each result is a copied tabular projection, not a lossless serialization of the complete experiment record. Retain the source record, which contains provenance and configuration not repeated in every row. In particular, an empty edge table alone cannot establish the graph's direction or allocated nodes.

Each view is limited to 250,000 rows. Design values that would lose integer precision when converted to float64 are rejected. The adapters do not silently drop missing metric values or pair additional observations.

Run `python -m unittest discover -s tests/experiment -p test_research_tables.py` in an environment with the optional packages to validate all 20 combinations. Tests for missing optional packages skip; CSV and record validation tests still run.
