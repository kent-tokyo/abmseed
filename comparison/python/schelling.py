"""Compare the Rust wheel with a NumPy implementation of the same model.

The initial grid is a shared input. Both engines own their state and produce
matching final snapshots. Time includes model construction and final statistics.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import math
from time import perf_counter
import sys

import abmseed
import numpy as np

from random_streams import draw, sample


class NumpyTown:
    def __init__(self, side, cells, threshold, seed):
        self.side = side
        self.cells = np.frombuffer(cells, dtype=np.uint8).copy().reshape(side, side)
        self.positions = np.flatnonzero(self.cells.ravel())
        self.groups = self.cells.ravel()[self.positions]
        self.threshold = threshold
        self.seed = seed
        self.tick = 0
        self.moves = 0

    def count_neighbors(self):
        same = np.zeros_like(self.cells)
        occupied = np.zeros_like(self.cells)
        for dy, dx in ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)):
            neighbor = np.roll(self.cells, (dy, dx), axis=(0, 1))
            same += neighbor == self.cells
            occupied += neighbor != 0
        return same.ravel()[self.positions].astype(np.uint16), occupied.ravel()[self.positions].astype(np.uint16)

    def step(self):
        same, occupied = self.count_neighbors()
        cells = self.cells.ravel()
        ids = np.flatnonzero(100 * same < self.threshold * occupied)
        vacancies = np.flatnonzero(cells == 0)
        self.moves = 0
        if ids.size and vacancies.size:
            unsigned_ids = ids.astype(np.uint64)
            targets = vacancies[sample(self.seed, self.tick, unsigned_ids, vacancies.size)]
            priorities = draw(self.seed, self.tick, unsigned_ids, 3)
            # Sort by destination, then descending priority and ascending agent ID.
            order = np.lexsort((ids, ~priorities, targets))
            ordered_targets = targets[order]
            first = np.concatenate(([True], ordered_targets[1:] != ordered_targets[:-1]))
            winning = order[first]
            moved = ids[winning]
            cells[self.positions[moved]] = 0
            cells[targets[winning]] = self.groups[moved]
            self.positions[moved] = targets[winning]
            self.moves = len(moved)
        self.tick += 1

    def stats(self):
        same, occupied = self.count_neighbors()
        shares = np.divide(same[occupied != 0], occupied[occupied != 0])
        return {
            "tick": self.tick, "moves": self.moves,
            "population": len(self.positions),
            "unhappy_count": int(np.count_nonzero(100 * same < self.threshold * occupied)),
            "same_neighbor_share": float(shares.mean()) if shares.size else None,
        }

    def snapshot(self):
        return self.cells.tobytes()


def compare_stats(rust, numpy):
    rust_share = rust["same_neighbor_share"]
    numpy_share = numpy["same_neighbor_share"]
    assert {k: v for k, v in rust.items() if k != "same_neighbor_share"} == {
        k: v for k, v in numpy.items() if k != "same_neighbor_share"
    }
    if rust_share is None:
        assert numpy_share is None
    else:
        assert numpy_share is not None and math.isclose(rust_share, numpy_share, rel_tol=0, abs_tol=1e-12)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", type=int, default=256)
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--backend", choices=("numpy", "mesa", "mesa-frames"), default="numpy")
    args = parser.parse_args()
    town_type = NumpyTown
    if args.backend == "mesa":
        from mesa_town import MesaTown
        town_type = MesaTown
    elif args.backend == "mesa-frames":
        from mesa_frames_town import FramesTown
        town_type = FramesTown
    if args.side < 3 or min(args.seeds, args.steps, args.workers, args.samples) < 1:
        parser.error("side must be at least 3 and all other counts positive")
    cells = [abmseed.Schelling(args.side, args.side, 80, 30, seed).snapshot() for seed in range(args.seeds)]
    cases = [(grid, threshold, seed) for seed, grid in enumerate(cells) for threshold in (30, 40)]

    def rust(case):
        grid, threshold, seed = case
        town = abmseed.Schelling.from_cells(args.side, args.side, grid, threshold, seed)
        return town.step(args.steps), town.snapshot()

    def competitor(case):
        grid, threshold, seed = case
        town = town_type(args.side, grid, threshold, seed)
        for _ in range(args.steps):
            town.step()
        return town.stats(), town.snapshot()

    # Check intermediate states as well as every timed run's final state.
    for grid, threshold, seed in cases[:2]:
        r = abmseed.Schelling.from_cells(args.side, args.side, grid, threshold, seed)
        n = town_type(args.side, grid, threshold, seed)
        for _ in range(args.steps):
            stats = r.step(1)
            n.step()
            assert r.snapshot() == n.snapshot()
            compare_stats(stats, n.stats())

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        def run(engine):
            start = perf_counter()
            results = list(pool.map(engine, cases))
            return perf_counter() - start, results

        _, expected = run(rust)
        writer = csv.writer(sys.stdout)
        writer.writerow(("sample", "abmseed_seconds", f"{args.backend}_seconds"))
        for iteration in range(args.samples):
            seconds = [0.0, 0.0]
            for engine in (iteration % 2, 1 - iteration % 2):
                seconds[engine], actual = run((rust, competitor)[engine])
                for (r_stats, r_grid), (stats, grid) in zip(expected, actual, strict=True):
                    assert r_grid == grid
                    compare_stats(r_stats, stats)
            writer.writerow((iteration + 1, *seconds))
            sys.stdout.flush()


if __name__ == "__main__":
    main()
