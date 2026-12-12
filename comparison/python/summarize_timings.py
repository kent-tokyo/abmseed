"""Summarize paired wall-clock samples emitted by the Rust and Python comparisons."""
import argparse
import csv
import json
import math
from pathlib import Path
import random
from statistics import median


def summarize_pairs(pairs):
    if not pairs or any(not math.isfinite(x) or x <= 0 for pair in pairs for x in pair):
        raise ValueError("expected at least one pair of positive finite timings")
    ratios = [rival / abmseed for abmseed, rival in pairs]
    interval = None
    if len(pairs) >= 10:
        rng = random.Random(17)
        estimates = sorted(median(rng.choices(ratios, k=len(ratios))) for _ in range(10000))
        interval = [estimates[249], estimates[9749]]
    return {
        "samples": len(pairs),
        "abmseed_median_seconds": median(pair[0] for pair in pairs),
        "competitor_median_seconds": median(pair[1] for pair in pairs),
        "median_speed_ratio": median(ratios),
        "paired_speed_ratio_ci95": interval,
    }


def summarize(path: Path, threads: int | None = None):
    with path.open(newline="") as source:
        reader = csv.DictReader(source)
        columns = reader.fieldnames or []
        unit = "us" if "abmseed_us" in columns else "seconds"
        to_seconds = 1e-6 if unit == "us" else 1
        abmseed = f"abmseed_{unit}"
        suffix = f"_{unit}"
        competitors = [key for key in columns if key.endswith(suffix) and key != abmseed]
        if len(competitors) != 1 or abmseed not in columns:
            raise ValueError(f"{path}: expected abmseed and one competitor timing column")
        if "threads" in columns and threads is None:
            raise ValueError(f"{path}: select a thread count with --threads")
        if "threads" not in columns and threads is not None:
            raise ValueError(f"{path}: no threads column")
        competitor = competitors[0]
        pairs = [
            (float(row[abmseed]) * to_seconds, float(row[competitor]) * to_seconds)
            for row in reader
            if threads is None or int(row["threads"]) == threads
        ]
    return {"competitor": competitor.removesuffix(suffix), **summarize_pairs(pairs)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", nargs="+", type=Path)
    parser.add_argument("--threads", type=int, help="make a separate summary for this thread count")
    args = parser.parse_args()
    try:
        print(json.dumps([summarize(path, args.threads) for path in args.samples], indent=2))
    except (KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
