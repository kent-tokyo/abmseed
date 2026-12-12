"""Replay the evaluator's synchronous model using Modelly's time loop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

import abmseed
from modelly import Model
import numpy as np

from random_streams import sample
from schelling import NumpyTown, compare_stats


class SynchronousTown(Model):
    def __init__(self, side, grid, threshold, seed):
        super().__init__(rng=seed)
        self.town = NumpyTown(side, grid, threshold, seed)
        self.collect_trace = False
        self.last_trace = None

    def step(self):
        self.last_trace = self.town.step(trace=self.collect_trace)


def compare(seed, thresholds):
    grid = abmseed.Schelling(256, 256, 80, 30, seed).snapshot()
    stats = []
    for threshold in thresholds:
        model = SynchronousTown(256, grid, threshold, seed)
        model.run_for(100)
        stats.append(model.town.stats())
    return stats


def decision(trace, index):
    before, same, occupied, unhappy, targets, after = trace
    return {
        "id": int(index), "from": int(before[index]),
        "same": int(same[index]), "occupied": int(occupied[index]),
        "unhappy": bool(unhappy[index]),
        "target": int(targets[index]) if targets[index] >= 0 else None,
        "moved": bool(before[index] != after[index]),
    }


def replay(seed, thresholds):
    grid = abmseed.Schelling(256, 256, 80, 30, seed).snapshot()
    left, right = (SynchronousTown(256, grid, threshold, seed) for threshold in thresholds)
    left.collect_trace = right.collect_trace = True
    first_decision = first_movement = None
    for tick in range(1, 101):
        left.run_for(1)
        right.run_for(1)
        a, b = left.last_trace, right.last_trace
        if first_decision is None:
            changed = np.flatnonzero(np.logical_or.reduce([p != q for p, q in zip(a, b, strict=True)]))
            if changed.size:
                index = changed[0]
                first_decision = {
                    "tick": tick, "baseline": decision(a, index), "treatment": decision(b, index)
                }
        if first_movement is None:
            changed = np.flatnonzero(a[-1] != b[-1])
            if changed.size:
                index = changed[0]
                first_movement = {
                    "tick": tick, "baseline": decision(a, index), "treatment": decision(b, index)
                }
        if first_decision is not None and first_movement is not None:
            break
    return first_decision, first_movement


def interval(differences):
    ids = np.arange(len(differences), dtype=np.uint64)
    means = sorted(
        float(np.mean(differences[sample(0, tick, ids, len(ids), stream=64)]))
        for tick in range(1000)
    )
    return [float(differences.mean()), means[24], means[974]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("A", "B"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    start, thresholds, trace_seed = (0, [30, 40], 75) if args.case == "A" else (100, [25, 45], 175)
    seeds = list(range(start, start + 100))
    with ThreadPoolExecutor(max_workers=4) as pool:
        actual = list(pool.map(lambda seed: compare(seed, thresholds), seeds))
    differences = np.array([b["same_neighbor_share"] - a["same_neighbor_share"] for a, b in actual])
    first_decision, first_movement = replay(trace_seed, thresholds)
    result = {
        "case": args.case, "mean_and_ci95": interval(differences),
        "first_decision": first_decision, "first_movement": first_movement,
    }
    if args.verify:
        expected = abmseed.compare(256, 256, 80, thresholds, seeds, 100)
        for (a, b), pair in zip(actual, expected["pairs"], strict=True):
            compare_stats(pair["baseline"], a)
            compare_stats(pair["treatment"], b)
        np.testing.assert_allclose(result["mean_and_ci95"], expected["mean_and_ci95"], rtol=0, atol=1e-12)
        record = abmseed.create_record(256, 256, 80, thresholds, trace_seed, 100)
        expected_trace = abmseed.replay_record(record)
        assert first_decision == expected_trace["first_decision"]
        assert first_movement == expected_trace["first_movement"]
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    main()
