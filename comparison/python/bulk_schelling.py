"""Time a user-written Schelling model: NumPy only against abmseed.bulk.

Run from this directory with abmseed and NumPy installed. Both versions are
checked against the built-in model first, on the same initial grids.
"""
import argparse
from statistics import median
from time import perf_counter

import abmseed
import numpy as np
from abmseed import bulk

from schelling import NumpyTown


class BulkTown:
    def __init__(self, side, grid, threshold, seed):
        self.grid = np.frombuffer(grid, np.uint8).copy().reshape(side, side)
        self.cells = self.grid.ravel()
        self.positions = np.flatnonzero(self.cells)
        self.threshold, self.seed, self.tick = threshold, seed, 0

    def step(self):
        same, occupied = bulk.neighbor_counts(self.grid)
        positions = self.positions
        unhappy = 100 * same.astype(np.int16) < self.threshold * occupied.astype(np.int16)
        ids = np.flatnonzero(unhappy.ravel()[positions])
        vacant = np.flatnonzero(self.cells == 0)
        if ids.size and vacant.size:
            targets = np.full(len(positions), -1)
            targets[ids] = vacant[bulk.samples(self.seed, self.tick, ids, 2, vacant.size)]
            priorities = np.zeros(len(positions), np.uint64)
            priorities[ids] = bulk.draws(self.seed, self.tick, ids, 3)
            bulk.move(self.cells, positions, targets, bulk.resolve(targets, priorities))
        self.tick += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", type=int, default=32)
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    cases = [(seed, abmseed.Schelling(args.side, args.side, 80, 40, seed).snapshot())
             for seed in range(args.seeds)]

    expected = [abmseed.Schelling.from_cells(args.side, args.side, grid, 40, seed)
                for seed, grid in cases]
    for town in expected:
        town.step(args.steps)

    seconds = {}
    for _ in range(args.samples):
        for name, kind in (("numpy", NumpyTown), ("bulk", BulkTown)):
            start = perf_counter()
            towns = []
            for seed, grid in cases:
                town = kind(args.side, grid, 40, seed)
                for _ in range(args.steps):
                    town.step()
                towns.append(town)
            seconds.setdefault(name, []).append((perf_counter() - start) / args.seeds)
            for town, built_in in zip(towns, expected, strict=True):
                assert town.cells.tobytes() == built_in.snapshot()
    numpy_ms, bulk_ms = (1000 * median(seconds[name]) for name in ("numpy", "bulk"))
    print(f"numpy {numpy_ms:.3f} ms, bulk {bulk_ms:.3f} ms, ratio {numpy_ms / bulk_ms:.1f}")


if __name__ == "__main__":
    main()
