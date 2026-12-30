"""Time abmseed.bulk neighbor search and sampling against NumPy.

Run with abmseed and NumPy installed. Every pair of results is checked for
equality. Prints the best of several runs in milliseconds.
"""
from time import perf_counter

import numpy as np
from abmseed import bulk

REPEATS = 7


def compare(label, numpy_version, bulk_version):
    times, results = [], []
    for run in (numpy_version, bulk_version):
        best = float("inf")
        for _ in range(REPEATS):
            start = perf_counter()
            result = run()
            best = min(best, perf_counter() - start)
        times.append(1000 * best)
        results.append(result)
    for a, b in zip(*(r if isinstance(r, tuple) else (r,) for r in results), strict=True):
        assert np.array_equal(a, b), label
    print(f"{label}: numpy {times[0]:.3f} ms, bulk {times[1]:.3f} ms, "
          f"ratio {times[0] / times[1]:.1f}")


def grid_neighbors(points, radius, side):
    """Neighbors in a wrapping square through a sorted cell list, without loops
    over points."""
    cells = max(int(side // radius), 1)
    cell = (points // (side / cells)).astype(np.int64) % cells
    key = cell[:, 1] * cells + cell[:, 0]
    order = np.argsort(key, kind="stable")
    start = np.searchsorted(key[order], np.arange(cells * cells + 1))
    ids = np.arange(len(points))
    left, right = [], []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            near = (cell[:, 1] + dy) % cells * cells + (cell[:, 0] + dx) % cells
            count = start[near + 1] - start[near]
            i = np.repeat(ids, count)
            within = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
            j = order[within + np.repeat(start[near], count)]
            d = np.abs(points[i] - points[j])
            d = np.minimum(d, side - d)
            keep = ((d * d).sum(1) <= radius * radius) & (i != j)
            left.append(i[keep])
            right.append(j[keep])
    i, j = np.concatenate(left), np.concatenate(right)
    offsets = np.concatenate([[0], np.cumsum(np.bincount(i, minlength=len(points)))])
    return offsets, j[np.lexsort((j, i))]


def uniform(ids):
    return (bulk.draws(1, 2, ids, 3) >> np.uint64(11)) * 2.0**-53


def main():
    generator = np.random.default_rng(1)
    for count, side in ((1_000, 100.0), (100_000, 1000.0)):
        points = generator.random((count, 2)) * side
        compare(f"radius_neighbors n={count}", lambda: grid_neighbors(points, 3.0, side),
                lambda: bulk.radius_neighbors(points, 3.0, size=(side, side)))
    for count in (10_000, 1_000_000):
        ids = np.arange(count)
        for size in (10, 1000, 1_000_000):
            weights = generator.random(size)

            def numpy_weighted():
                total = weights.cumsum()
                return np.searchsorted(total, uniform(ids) * total[-1], side="right")

            compare(f"weighted_samples n={count} weights={size}", numpy_weighted,
                    lambda: bulk.weighted_samples(1, 2, ids, 3, weights))
        for size in (3, 20):
            matrix = generator.random((size, size))
            matrix /= matrix.sum(1, keepdims=True)
            states = generator.integers(0, size, count)

            def numpy_transition():
                total = matrix.cumsum(1)[states]
                return (total <= (uniform(ids) * total[:, -1])[:, None]).sum(1)

            compare(f"transition n={count} states={size}", numpy_transition,
                    lambda: bulk.transition(states, matrix, 1, 2, ids, 3))


if __name__ == "__main__":
    main()
