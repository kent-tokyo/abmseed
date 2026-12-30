# Schelling segregation model in Python

The Schelling model shows how a mild preference for similar neighbors can produce strong segregation. With abmseed you can run it from Python in a few lines: the simulation itself runs in Rust, and the same seed gives the same grid every time.

```sh
python -m pip install abmseed
```

## Run the model

Arguments are width, height, occupancy (percent), threshold (percent) and seed.

```python
import abmseed as ab

town = ab.Schelling(100, 100, 80, 30, 17)
before = town.step(0)
after = town.step(100)
print(before["same_neighbor_share"], after["same_neighbor_share"])
```

`same_neighbor_share` is the average share of occupied neighbors that belong to the resident's own group.

## Rules

- The grid wraps in both directions, and each resident looks at the occupied cells among its eight neighbors.
- A resident whose share of similar neighbors is below the threshold wants to move to a cell that was vacant at the start of the step.
- When several residents pick the same cell, a random draw selects one of them.
- Updates are synchronous. Results can differ from implementations that move residents one at a time.

## Compare two thresholds on the same starting grids

`compare` runs both thresholds from identical initial grids, one pair per seed, and returns the mean difference with a 95% bootstrap interval.

```python
result = ab.compare(64, 64, 80, [30, 40], list(range(20)), 50)
print(result["mean_and_ci95"])  # [mean, lower, upper]
```

## Look at the grid

```python
cells = town.snapshot()  # row-major bytes: 0 vacant, 1 and 2 are the groups
print(len(cells), sorted(set(cells)))
```

To draw it with matplotlib, install `abmseed[plot]` and see [Plotting abmseed models](../visualization.md). You can also try the model in the browser in the [Model Gallery](https://kent-tokyo.github.io/abmseed/gallery/).

## Next

- [Sensitivity analysis of an agent-based model](sensitivity-analysis.md)
- [All built-in models](../models.md)
