"""Check optional NumPy integration against the installed wheel."""
import numpy as np
import abmseed

town = abmseed.Schelling.from_cells(3, 4, [1, 2, 0] * 4, 40, 17)
array = town.snapshot_numpy()
assert array.shape == (4, 3)
assert array.dtype == np.uint8
assert not array.flags.writeable
assert array.tobytes() == town.snapshot()
saved = array.copy()
town.step(3)
assert np.array_equal(array, saved)
assert town.snapshot_numpy().tobytes() == town.snapshot()

# abmseed.bulk
from abmseed import bulk


def rejects(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{call.__name__} accepted {args} {kwargs}")


def brute(grid, state, periodic, moore):
    height, width = grid.shape
    out = np.zeros_like(grid)
    offsets = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    if moore:
        offsets += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    for y in range(height):
        for x in range(width):
            for dy, dx in offsets:
                ny, nx = y + dy, x + dx
                if periodic:
                    ny, nx = ny % height, nx % width
                elif not (0 <= ny < height and 0 <= nx < width):
                    continue
                value = grid[ny, nx]
                if state == "same":
                    out[y, x] += grid[y, x] != 0 and value == grid[y, x]
                else:
                    out[y, x] += value != 0 if state is None else value == state
    return out


generator = np.random.default_rng(1)
for height, width in [(3, 3), (3, 7), (8, 5)]:
    grid = generator.integers(0, 3, (height, width), dtype=np.uint8)
    for boundary in ("periodic", "open"):
        for neighborhood in ("moore", "von_neumann"):
            options = dict(boundary=boundary, neighborhood=neighborhood)
            flags = (boundary == "periodic", neighborhood == "moore")
            same, occupied = bulk.neighbor_counts(grid, **options)
            assert np.array_equal(same, brute(grid, "same", *flags))
            assert np.array_equal(occupied, brute(grid, None, *flags))
            assert np.array_equal(bulk.count_neighbors(grid, 2, **options), brute(grid, 2, *flags))
rejects(bulk.neighbor_counts, np.zeros((2, 5), np.uint8))
rejects(bulk.neighbor_counts, np.zeros((5, 5), np.int64))
rejects(bulk.count_neighbors, grid, 0, boundary="open")

ids = np.array([0, 5, 5, 2**32 - 1])
assert bulk.draws(7, 3, ids, 2).tolist() == [abmseed.random_draw(7, 3, int(i), 2) for i in ids]
assert bulk.samples(7, 3, ids, 2, 10).tolist() == [abmseed.random_sample(7, 3, int(i), 2, 10) for i in ids]
assert bulk.draws(7, 3, [], 2).size == 0
rejects(bulk.draws, 0, 0, [-1], 0)
rejects(bulk.draws, 0, 0, [2**32], 0)
rejects(bulk.draws, 0, 0, [1.5], 0)

winners = bulk.resolve([4, 4, 4, -1, 2], np.array([1, 9, 9, 100, 0], np.uint64))
assert winners.tolist() == [False, True, False, False, True]
rejects(bulk.resolve, [1], [-1])
# Targets too large for the lookup table take the sorting path.
far = bulk.resolve([2**40, 2**40, -1, 7], np.array([1, 2, 3, 4], np.uint64))
assert far.tolist() == [False, True, False, True]

cells = np.array([1, 2, 0, 0], np.uint8)
positions = np.array([0, 1])
assert bulk.move(cells, positions, [2, 3], np.array([True, True])) == 2
assert cells.tolist() == [0, 0, 1, 2] and positions.tolist() == [2, 3]
for targets in ([0, 0], [3, -1], [9, 0]):
    rejects(bulk.move, cells, positions, targets, np.array([True, True]))
    assert cells.tolist() == [0, 0, 1, 2] and positions.tolist() == [2, 3]
rejects(bulk.move, cells.astype(np.int64), positions, [0, 1], np.array([True, True]))

agents = bulk.AgentSet(4, wealth=10, age=np.arange(4))
agents["wealth"] += 1
assert agents.remove(agents["age"] >= 2) == 2
assert agents.add(2, wealth=0, age=7).tolist() == [4, 5]
assert agents.ids.tolist() == [0, 1, 4, 5] and agents["wealth"].tolist() == [11, 11, 0, 0]
agents["wealth"] = 3
assert agents["wealth"].tolist() == [3, 3, 3, 3] and len(agents) == 4
rejects(agents.add, 1, wealth=0)
rejects(agents.remove, [True])


# A model written with bulk operations reproduces the built-in Schelling model.
def bulk_schelling(grid, threshold, seed, steps, town):
    cells = grid.ravel()
    positions = np.flatnonzero(cells)
    for tick in range(steps):
        same, occupied = bulk.neighbor_counts(grid)
        wanted = threshold * occupied.ravel()[positions].astype(np.int64)
        ids = np.flatnonzero(100 * same.ravel()[positions].astype(np.int64) < wanted)
        vacant = np.flatnonzero(cells == 0)
        if ids.size and vacant.size:
            targets = np.full(len(positions), -1)
            targets[ids] = vacant[bulk.samples(seed, tick, ids, 2, vacant.size)]
            priorities = np.zeros(len(positions), np.uint64)
            priorities[ids] = bulk.draws(seed, tick, ids, 3)
            bulk.move(cells, positions, targets, bulk.resolve(targets, priorities))
        town.step(1)
        assert town.snapshot() == cells.tobytes(), tick


for seed in range(3):
    town = abmseed.Schelling(16, 12, 80, 40, seed)
    grid = town.snapshot_numpy().copy()
    town.set_parallel(True)
    bulk_schelling(grid, 40, seed, 30, town)
print("bulk operations ok")
