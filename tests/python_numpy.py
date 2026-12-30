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


# A cell left in the same call is not free, whatever the order of the agents.
for order in ([0, 1], [1, 0]):
    cells = np.array([1, 2, 0], np.uint8)
    positions = np.array([0, 1])[order]
    targets = np.array([1, 2])[order]
    rejects(bulk.move, cells, positions, targets, np.array([True, True]))
    assert cells.tolist() == [1, 2, 0] and positions.tolist() == np.array([0, 1])[order].tolist()
# Positions are checked for every agent, moving or not.
for positions in ([0, 0], [0, 2], [0, 9], [0, -1]):
    cells = np.array([1, 2, 0, 0], np.uint8)
    rejects(bulk.move, cells, np.array(positions), [3, 3], np.array([True, False]))
    assert cells.tolist() == [1, 2, 0, 0]


def reference_move(cells, positions, targets, winners):
    """The rules of bulk.move, written the slow way."""
    size = len(cells)
    if not all(0 <= p < size and cells[p] for p in positions):
        return None
    if len(set(positions)) != len(positions):
        return None
    goals = [t for t, w in zip(targets, winners) if w]
    if not all(0 <= t < size and not cells[t] for t in goals) or len(set(goals)) != len(goals):
        return None
    cells, positions = list(cells), list(positions)
    for agent, target in enumerate(targets):
        if winners[agent]:
            cells[target], cells[positions[agent]] = cells[positions[agent]], 0
            positions[agent] = target
    return cells, positions


outcomes = set()
for trial in range(3000):
    size = int(generator.integers(1, 12))
    cells = generator.integers(0, 3, size, dtype=np.uint8)
    occupied = np.flatnonzero(cells)
    count = int(generator.integers(0, len(occupied) + 1))
    positions = generator.permutation(occupied)[:count].astype(np.int64)
    if count and trial % 7 == 0:
        positions[0] = generator.integers(-1, size + 1)
    targets = generator.integers(-1, size + 1, count)
    winners = generator.random(count) < 0.5
    expected = reference_move(cells.tolist(), positions.tolist(), targets.tolist(), winners.tolist())
    order = generator.permutation(count)
    for p, t, w in ((positions, targets, winners), (positions[order], targets[order], winners[order])):
        got_cells, got_positions = cells.copy(), p.copy()
        if expected is None:
            rejects(bulk.move, got_cells, got_positions, t, w)
            assert np.array_equal(got_cells, cells) and np.array_equal(got_positions, p)
        else:
            assert bulk.move(got_cells, got_positions, t, w) == w.sum()
            assert got_cells.tolist() == expected[0]
            back = np.argsort(order) if p is not positions else slice(None)
            assert got_positions[back].tolist() == expected[1]
    outcomes.add(expected is None)
assert outcomes == {True, False}

# Counts are non-negative integers and a failed add changes nothing.
for count in (-1, 1.5, True, "2", 2**32 + 1):
    rejects(bulk.AgentSet, count)
agents = bulk.AgentSet(3)
for count in (-1, 1.5, False, 2**32 - 2):
    rejects(agents.add, count)
assert agents.add(np.int64(2)).tolist() == [3, 4] and agents.ids.tolist() == [0, 1, 2, 3, 4]

# IDs stay unique and ascending, and are never reused.
agents, seen = bulk.AgentSet(5), set(range(5))
for _ in range(300):
    if generator.random() < 0.5:
        new = agents.add(int(generator.integers(0, 6))).tolist()
        assert not seen.intersection(new)
        seen.update(new)
    else:
        agents.remove(generator.random(len(agents)) < 0.3)
    assert np.all(np.diff(agents.ids) > 0) and set(agents.ids.tolist()) <= seen

# Attribute values are never truncated, wrapped or cut off.
agents = bulk.AgentSet(2, small=np.int8(1), total=np.uint64(1), name="ab", real=np.float32(1),
                       flag=True)
for column, value in [("small", 300), ("small", 1.9), ("small", np.nan), ("total", -1),
                      ("name", "abc"), ("name", 5), ("small", "5"), ("real", 1e300),
                      ("real", 1j), ("real", 2**24 + 1), ("flag", 2)]:
    before = agents[column].copy()
    rejects(agents.__setitem__, column, value)
    assert np.array_equal(agents[column], before), column
    values = dict(small=1, total=1, name="a", real=1, flag=False)
    values[column] = value
    rejects(agents.add, 1, **values)
    assert len(agents) == 2 and len(agents["small"]) == 2
agents["small"] = 2.0
agents["total"] = np.array([3, 4])
agents["real"] = 0.1
agents.add(1, small=-128, total=0, name="z", real=np.inf, flag=0)
assert agents["small"].tolist() == [2, 2, -128] and agents["small"].dtype == np.int8
assert agents["total"].tolist() == [3, 4, 0] and agents["name"].tolist() == ["ab", "ab", "z"]
agents.add(0, small=[], total=[], name=[], real=[], flag=[])
assert len(agents) == 3

# radius_neighbors matches comparing every pair.
def all_pairs(points, radius, size):
    out = []
    for i, p in enumerate(points):
        d = np.abs(points - p)
        if size is not None:
            d = np.abs(points % size - p % size)
            d = np.minimum(d, np.asarray(size) - d)
        near = np.flatnonzero((d * d).sum(axis=1) <= radius * radius)
        out.append(near[near != i].tolist())
    return out


for trial in range(300):
    count = int(generator.integers(0, 40))
    radius = float(generator.uniform(0.1, 4))
    size = None
    if trial % 2:
        size = (float(generator.uniform(2, 6)) * radius, float(generator.uniform(2, 6)) * radius)
    points = generator.uniform(-10, 10, (count, 2))
    if trial % 5 == 0:
        points = np.round(points)  # ties and points on the radius
        radius = float(round(radius)) + 1
        size = None if size is None else (4 * radius, 5 * radius)
    offsets, indices = bulk.radius_neighbors(points, radius, size=size)
    got = [indices[offsets[i]:offsets[i + 1]].tolist() for i in range(count)]
    assert offsets.shape == (count + 1,) and got == all_pairs(points, radius, size), trial
for bad in [dict(points=[[0.0, np.nan]], radius=1), dict(points=[[0.0, 0.0]], radius=0),
            dict(points=[0.0, 0.0], radius=1), dict(points=[[0.0, 0.0]], radius=1, size=(1.0, 5.0))]:
    rejects(bulk.radius_neighbors, **bad)


# weighted_samples and transition follow the documented draw.
def uniform(ids):
    return (bulk.draws(4, 5, ids, 6) >> np.uint64(11)) * 2.0**-53


ids = np.arange(5000)
for weights in ([1.0], [0, 2, 0, 1, 0], generator.random(1000)):
    total = np.cumsum(np.asarray(weights, float))
    expected = np.searchsorted(total, uniform(ids) * total[-1], side="right")
    got = bulk.weighted_samples(4, 5, ids, 6, weights)
    assert np.array_equal(got, expected) and np.all(np.asarray(weights)[got] > 0)
matrix = np.array([[0.2, 0.0, 0.8], [0.0, 1.0, 0.0], [0.5, 0.5, 0.0]])
states = generator.integers(0, 3, len(ids))
total = matrix.cumsum(axis=1)[states]
expected = (total <= (uniform(ids) * total[:, -1])[:, None]).sum(axis=1)
assert np.array_equal(bulk.transition(states, matrix, 4, 5, ids, 6), expected)
assert bulk.transition([], matrix, 4, 5, [], 6).size == 0
for weights in ([], [0, 0], [-1, 2], [np.nan], [np.inf], [[1]]):
    rejects(bulk.weighted_samples, 4, 5, ids, 6, weights)
for bad_states, bad_matrix in [([3], matrix), ([-1], matrix), ([0, 0], matrix),
                               ([0], [[0.5, 0.4], [0, 1]]), ([0], [[1.5, -0.5], [0, 1]]),
                               ([0], [[1.0, 0.0]])]:
    rejects(bulk.transition, bad_states, bad_matrix, 4, 5, [0], 6)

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
