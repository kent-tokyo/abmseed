"""Summarize paired wall-clock samples emitted by the Python comparison."""
import argparse
import csv
import json
import math
from pathlib import Path
import random
from statistics import median


def summarize(path: Path):
    with path.open(newline="") as source:
        reader = csv.DictReader(source)
        columns = reader.fieldnames or []
        competitors = [key for key in columns if key.endswith("_seconds") and key != "abmseed_seconds"]
        if len(competitors) != 1 or "abmseed_seconds" not in columns:
            raise ValueError("expected abmseed_seconds and one competitor timing column")
        competitor = competitors[0]
        pairs = [(float(row["abmseed_seconds"]), float(row[competitor])) for row in reader]
    if not pairs or any(not math.isfinite(x) or x <= 0 for pair in pairs for x in pair):
        raise ValueError("expected at least one pair of positive finite timings")
    ratios = [rival / abmseed for abmseed, rival in pairs]
    interval = None
    if len(pairs) >= 10:
        rng = random.Random(17)
        estimates = sorted(median(rng.choices(ratios, k=len(ratios))) for _ in range(10000))
        interval = [estimates[249], estimates[9749]]
    return {
        "competitor": competitor.removesuffix("_seconds"),
        "samples": len(pairs),
        "abmseed_median_seconds": median(pair[0] for pair in pairs),
        "competitor_median_seconds": median(pair[1] for pair in pairs),
        "median_speed_ratio": median(ratios),
        "paired_speed_ratio_ci95": interval,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps([summarize(path) for path in args.samples], indent=2))
    except (KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
