# Bulk array operations: `abmseed.bulk`

For models written in Python. Keep agent state in NumPy arrays and pass whole arrays to Rust instead of looping in Python. Requires NumPy.

| Name | What it does |
| --- | --- |
| `neighbor_counts(grid)` | `(same, occupied)` neighbor counts for every cell; 0 is an empty cell |
| `count_neighbors(grid, state)` | neighbors equal to `state`, or non-zero when `state` is omitted |
| `draws`, `samples` | the draws of `random_draw` / `random_sample` for an array of agent IDs |
| `resolve(targets, priorities)` | one winner per contested target (highest priority, then lowest index) |
| `move(cells, positions, targets, winners)` | move the winners in place, all or nothing, in any agent order |
| `radius_neighbors(points, radius, size=None)` | the points within `radius` of each 2D point, as `(offsets, indices)`; `size` wraps the plane |
| `weighted_samples(seed, tick, ids, stream, weights)` | a reproducible index per agent, in proportion to the weights |
| `transition(states, matrix, seed, tick, ids, stream)` | the next state per agent from a transition probability matrix |
| `AgentSet` | one array per attribute with stable IDs, `add` and `remove` |

`boundary` is `"periodic"` (default) or `"open"`, and `neighborhood` is `"moore"` (default) or `"von_neumann"`. Arrays of the expected dtype are read without copying. Float arrays are rejected rather than truncated.

## Rules

- `move` checks everything against the grid as it was before the call. Every agent, moving or not, must be on its own occupied cell, and every winner must go to a distinct cell that was empty before the call. A cell that another agent leaves in the same call is not free, so the result does not depend on the order of the agents. To follow a vacated cell, call `move` again.
- `AgentSet` counts are non-negative integers, and IDs stay below 2**32.
- Columns keep their dtype. Assigning or adding a value that would change (1.9 into an integer column, 300 into `int8`, a longer string) raises `ValueError`. Rounding between floating point types is allowed, overflow is not.
- `neighbor_counts`, `count_neighbors`, `draws` and `samples` release the GIL while computing on a copy of their input. `resolve` and `move` keep it: `resolve` was measurably slower with the extra copies, and `move` writes your arrays in place.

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

## Grouping: use NumPy

There is no grouping operation here. `np.bincount` for sums and counts and `np.minimum.at` / `np.maximum.at` were within a factor of 2 of a Rust loop, so sums over groups or over graph neighbors stay in NumPy.

## Speed

`comparison/python/bulk_ops.py` compares the neighbor search and sampling with the fastest NumPy versions we wrote and checks that the results are equal. On a 4-vCPU Linux cloud container (2026-12-30, best of 7):

| Operation | Size | NumPy | `abmseed.bulk` | Ratio |
| --- | --- | ---: | ---: | ---: |
| Neighbor search, radius 3 | 100,000 points | 205.9 ms | 40.0 ms | 5.2 |
| Weighted samples, 10 weights | 1,000,000 agents | 35.2 ms | 12.3 ms | 2.9 |
| Weighted samples, 1,000 weights | 1,000,000 agents | 88.1 ms | 17.1 ms | 5.2 |
| Transition, 3 states | 1,000,000 agents | 45.3 ms | 12.3 ms | 3.7 |
| Transition, 20 states | 1,000,000 agents | 119.5 ms | 14.5 ms | 8.2 |

`weighted_samples` with a million different weights is limited by memory access and was only 1.6 times faster.

`comparison/python/bulk_schelling.py` times the same user-written Schelling model with NumPy only and with these operations, and checks both against the built-in model. On a 4-vCPU Linux cloud container (2026-12-27, 100 steps, medians):

| Grid | NumPy only | With `abmseed.bulk` | Ratio |
| --- | ---: | ---: | ---: |
| 32 × 32 (20 seeds) | 11.6 ms | 1.7 ms | 6.8 |
| 256 × 256 (3 seeds) | 51 ms per seed | 32 ms per seed | 1.6 |

The gain is large when a step is made of many small array calls. On large grids the remaining time is mostly NumPy indexing in the model itself, so the gain is smaller. The built-in models are still much faster than either.

`Schelling.set_parallel(True)` lets the built-in model use several threads from Python; results do not change.
