"""Compare the Rust wheel with a NumPy implementation of the same model.

The initial grid is a shared input. Both engines own their state and produce
matching final snapshots. Time includes model construction and final statistics.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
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

    def step(self, trace=False):
        same, occupied = self.count_neighbors()
        cells = self.cells.ravel()
        unhappy = 100 * same < self.threshold * occupied
        ids = np.flatnonzero(unhappy)
        vacancies = np.flatnonzero(cells == 0)
        self.moves = 0
        proposals = np.full(len(self.positions), -1, dtype=np.intp) if trace else None
        before = self.positions.copy() if trace else None
        if ids.size and vacancies.size:
            unsigned_ids = ids.astype(np.uint64)
            targets = vacancies[sample(self.seed, self.tick, unsigned_ids, vacancies.size)]
            priorities = draw(self.seed, self.tick, unsigned_ids, 3)
            if trace:
                proposals[ids] = targets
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
        if trace:
            return before, same, occupied, unhappy, proposals, self.positions.copy()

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


def lookup_backend(backend):
    if backend == "mesa":
        from mesa_town import MesaTown
        return MesaTown
    if backend == "mesa-frames":
        from mesa_frames_town import FramesTown
        return FramesTown
    return NumpyTown


def run_case(backend, side, steps, case):
    grid, threshold, seed = case
    if backend == "abmseed":
        town = abmseed.Schelling.from_cells(side, side, grid, threshold, seed)
        return town.step(steps), town.snapshot()

    town = lookup_backend(backend)(side, grid, threshold, seed)
    for _ in range(steps):
        town.step()
    return town.stats(), town.snapshot()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", type=int, default=256)
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--backend", choices=("numpy", "mesa", "mesa-frames"), default="numpy")
    parser.add_argument(
        "--executor", choices=("auto", "thread", "process"), default="auto",
        help="auto uses processes for Mesa and threads for NumPy and mesa-frames",
    )
    args = parser.parse_args()
    town_type = lookup_backend(args.backend)
    if args.side < 3 or min(args.seeds, args.steps, args.workers, args.samples) < 1:
        parser.error("side must be at least 3 and all other counts positive")
    cells = [abmseed.Schelling(args.side, args.side, 80, 30, seed).snapshot() for seed in range(args.seeds)]
    cases = [(grid, threshold, seed) for seed, grid in enumerate(cells) for threshold in (30, 40)]

    # Check intermediate states as well as every timed run's final state.
    for grid, threshold, seed in cases[:2]:
        r = abmseed.Schelling.from_cells(args.side, args.side, grid, threshold, seed)
        n = town_type(args.side, grid, threshold, seed)
        for _ in range(args.steps):
            stats = r.step(1)
            n.step()
            assert r.snapshot() == n.snapshot()
            compare_stats(stats, n.stats())

    processes = args.executor == "process" or (args.executor == "auto" and args.backend == "mesa")
    executor = ProcessPoolExecutor if processes else ThreadPoolExecutor
    rust = partial(run_case, "abmseed", args.side, args.steps)
    competitor = partial(run_case, args.backend, args.side, args.steps)
    with executor(max_workers=args.workers) as pool:
        def run(engine):
            start = perf_counter()
            results = list(pool.map(engine, cases))
            return perf_counter() - start, results

        _, expected = run(rust)
        run(competitor)
        writer = csv.writer(sys.stdout)
        writer.writerow(("sample", "abmseed_seconds", f"{args.backend}_seconds"))
        sys.stdout.flush()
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
