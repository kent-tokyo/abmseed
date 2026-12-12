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


def summarize_thread_scaling(path: Path, threads: int):
    if threads < 2:
        raise ValueError("compare a thread count of at least two against the one-thread run")

    timings = {1: {}, threads: {}}
    with path.open(newline="") as source:
        reader = csv.DictReader(source)
        required = {"threads", "sample", "abmseed_us"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path}: expected threads, sample and abmseed_us")
        for row in reader:
            count = int(row["threads"])
            if count not in timings:
                continue
            sample = int(row["sample"])
            if sample in timings[count]:
                raise ValueError(f"{path}: duplicate sample {sample} for {count} threads")
            timings[count][sample] = float(row["abmseed_us"]) * 1e-6

    baseline, parallel = timings[1], timings[threads]
    if not baseline or baseline.keys() != parallel.keys():
        raise ValueError(f"{path}: one-thread and {threads}-thread sample IDs must match")
    summary = summarize_pairs([(parallel[sample], baseline[sample]) for sample in sorted(baseline)])
    return {
        "threads": threads,
        "samples": summary["samples"],
        "one_thread_median_seconds": summary["competitor_median_seconds"],
        "parallel_median_seconds": summary["abmseed_median_seconds"],
        "median_speed_ratio": summary["median_speed_ratio"],
        "paired_speed_ratio_ci95": summary["paired_speed_ratio_ci95"],
    }


def summarize_activation_guards(path: Path):
    with path.open(newline="") as source:
        reader = csv.DictReader(source)
        required = {"sample", "checked_us", "unchecked_us"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path}: expected sample, checked_us and unchecked_us")
        times = {}
        for row in reader:
            sample = int(row["sample"])
            if sample in times:
                raise ValueError(f"{path}: duplicate sample {sample}")
            times[sample] = (int(row["unchecked_us"]), int(row["checked_us"]))

    pairs = [(unchecked * 1e-6, checked * 1e-6) for unchecked, checked in times.values()]
    summary = summarize_pairs(pairs)
    return {
        "samples": summary["samples"],
        "checked_median_seconds": summary["competitor_median_seconds"],
        "unchecked_median_seconds": summary["abmseed_median_seconds"],
        "checked_minus_unchecked_median_seconds": median(
            checked - unchecked for unchecked, checked in times.values()
        ) * 1e-6,
        "checked_to_unchecked_median_ratio": summary["median_speed_ratio"],
        "paired_ratio_ci95": summary["paired_speed_ratio_ci95"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", nargs="+", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--threads", type=int, help="make a separate summary for this thread count")
    mode.add_argument("--thread-scaling", type=int, metavar="THREADS",
                      help="compare abmseed at this thread count with its one-thread results")
    mode.add_argument("--activation-guards", action="store_true",
                      help="summarize checked and unchecked scheduler runs")
    args = parser.parse_args()
    try:
        if args.activation_guards:
            results = [summarize_activation_guards(path) for path in args.samples]
        elif args.thread_scaling is None:
            results = [summarize(path, args.threads) for path in args.samples]
        else:
            results = [summarize_thread_scaling(path, args.thread_scaling) for path in args.samples]
        print(json.dumps(results, indent=2))
    except (KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
