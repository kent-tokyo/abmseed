# Bulk array operations: `abmseed.bulk`

For models written in Python. Keep agent state in NumPy arrays and pass whole arrays to Rust instead of looping in Python. Requires NumPy.

| Name | What it does |
| --- | --- |
| `neighbor_counts(grid)` | `(same, occupied)` neighbor counts for every cell; 0 is an empty cell |
| `count_neighbors(grid, state)` | neighbors equal to `state`, or non-zero when `state` is omitted |
| `draws`, `samples` | the draws of `random_draw` / `random_sample` for an array of agent IDs |
| `resolve(targets, priorities)` | one winner per contested target (highest priority, then lowest index) |
| `move(cells, positions, targets, winners)` | move the winners in place, all or nothing |
| `AgentSet` | one array per attribute with stable IDs, `add` and `remove` |

`boundary` is `"periodic"` (default) or `"open"`, and `neighborhood` is `"moore"` (default) or `"von_neumann"`. Arrays of the expected dtype are read without copying. Float arrays are rejected rather than truncated.

```python
import numpy as np
import abmseed
from abmseed import bulk

town = abmseed.Schelling(32, 32, 80, 40, 1)
grid = town.snapshot_numpy().copy()
cells = grid.ravel()
positions = np.flatnonzero(cells)

for tick in range(10):
    same, occupied = bulk.neighbor_counts(grid)
    unhappy = 100 * same.astype(np.int16) < 40 * occupied.astype(np.int16)
    ids = np.flatnonzero(unhappy.ravel()[positions])
    vacant = np.flatnonzero(cells == 0)
    targets = np.full(len(positions), -1)
    targets[ids] = vacant[bulk.samples(1, tick, ids, 2, len(vacant))]
    priorities = np.zeros(len(positions), np.uint64)
    priorities[ids] = bulk.draws(1, tick, ids, 3)
    bulk.move(cells, positions, targets, bulk.resolve(targets, priorities))
    town.step(1)
    assert cells.tobytes() == town.snapshot()
```

## Speed

`comparison/python/bulk_schelling.py` times the same user-written Schelling model with NumPy only and with these operations, and checks both against the built-in model. On a 4-vCPU Linux cloud container (2026-12-27, 100 steps, medians):

| Grid | NumPy only | With `abmseed.bulk` | Ratio |
| --- | ---: | ---: | ---: |
| 32 × 32 (20 seeds) | 11.6 ms | 1.7 ms | 6.8 |
| 256 × 256 (3 seeds) | 51 ms per seed | 32 ms per seed | 1.6 |

The gain is large when a step is made of many small array calls. On large grids the remaining time is mostly NumPy indexing in the model itself, so the gain is smaller. The built-in models are still much faster than either.

`Schelling.set_parallel(True)` lets the built-in model use several threads from Python; results do not change.
