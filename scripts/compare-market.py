"""Compare market_phases binaries from two checkouts and save raw timings.

Build each with cargo build --release --locked -p benchmarks --bin market_phases.
Run python scripts/compare-market.py BASE_BINARY CANDIDATE_BINARY > market.json.
Use the same toolchain and host. Timings are in ns and exclude model destruction.
"""

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess


PHASES = ("setup", "in_stock", "sold_out", "total")


def measure(binary):
    lines = subprocess.check_output([binary.resolve(strict=True)], text=True).splitlines()
    stats, *samples = map(json.loads, lines)
    if len(samples) != 5 or any(
        len(row) != len(PHASES) or any(type(t) is not int or t <= 0 for t in row)
        or sum(row[:-1]) != row[-1] for row in samples
    ):
        raise ValueError(f"invalid phase measurements from {binary}")
    return stats, samples


def compare(base, candidate, pairs):
    rows = []
    reference = None
    for i in range(pairs):
        order = ("base", "candidate") if i % 2 == 0 else ("candidate", "base")
        row = {"first": order[0]}
        for label in order:
            stats, samples = measure(base if label == "base" else candidate)
            if reference is None:
                reference = stats
            if stats != reference:
                raise ValueError(f"market statistics differ in pair {i + 1} for {label}")
            row[label] = samples
        row["change_percent"] = {
            phase: 100 * (median(x[j] for x in row["candidate"])
                          / median(x[j] for x in row["base"]) - 1)
            for j, phase in enumerate(PHASES)
        }
        rows.append(row)
    return {
        "phases_ns": PHASES,
        "stats": reference,
        "pairs": rows,
        "median_change_percent": {
            phase: median(row["change_percent"][phase] for row in rows)
            for phase in PHASES
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--pairs", type=int, default=10)
    args = parser.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        parser.error("--pairs must be positive and even to balance run order")
    print(json.dumps(compare(args.base, args.candidate, args.pairs), indent=2))
