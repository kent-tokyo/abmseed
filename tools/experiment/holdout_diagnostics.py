"""Describe paired holdout outcomes without assuming a statistical model.

Only same_neighbor_share is analyzed. Differences are treatment minus baseline.
The results describe the selected simulation seeds, not empirical validity.
"""

import csv
import json
import math
import statistics
import sys

from .digest import load_json


def _seed(raw):
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
        raise ValueError("seeds must be canonical u64 decimal strings")
    value = int(raw)
    if not 0 <= value < 2**64 or str(value) != raw:
        raise ValueError("seeds must be canonical u64 decimal strings")
    return raw


def _share(value):
    if value is None:
        return None
    if type(value) not in (int, float):
        raise ValueError("share must be null or a number between zero and one")
    try:
        valid = math.isfinite(value) and 0 <= value <= 1
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("share must be null or a number between zero and one")
    return float(value)


def _quantile(sorted_values, fraction):
    pos = (len(sorted_values) - 1) * fraction
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def _candidate(holdout, index):
    if type(index) is not int or index < 0:
        raise ValueError("candidate indices must be nonnegative integers")
    candidates = holdout.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("candidates must be an array")
    matches = [
        c
        for c in candidates
        if isinstance(c, dict) and type(c.get("index")) is int and c["index"] == index
    ]
    if len(matches) != 1:
        raise ValueError("candidate index must identify exactly one candidate")
    outcomes = matches[0].get("outcomes")
    if not isinstance(outcomes, list):
        raise ValueError("outcomes must be an array")
    return outcomes


def paired_rows(holdout, baseline_index, treatment_index):
    if not isinstance(holdout, dict):
        raise ValueError("holdout must be an object")
    seeds = holdout.get("seeds")
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be a nonempty array")
    seeds = [_seed(s) for s in seeds]
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be distinct")
    left = _candidate(holdout, baseline_index)
    right = _candidate(holdout, treatment_index)
    if len(left) != len(seeds) or len(right) != len(seeds):
        raise ValueError("outcome counts must match seeds")
    rows = []
    for seed, a, b in zip(seeds, left, right):
        if (
            not isinstance(a, dict)
            or not isinstance(b, dict)
            or a.get("seed") != seed
            or b.get("seed") != seed
        ):
            raise ValueError("outcome seed order differs")
        try:
            x = _share(a["statistics"]["same_neighbor_share"])
            y = _share(b["statistics"]["same_neighbor_share"])
        except (KeyError, TypeError):
            raise ValueError("outcome statistics missing share") from None
        rows.append(
            {
                "seed": seed,
                "baseline": x,
                "treatment": y,
                "difference": y - x if x is not None and y is not None else None,
            }
        )
    return rows


def report(holdout, baseline_index, treatment_index):
    rows = paired_rows(holdout, baseline_index, treatment_index)
    pairs = [r for r in rows if r["difference"] is not None]
    differences = [r["difference"] for r in pairs]
    sorted_diff = sorted(differences)
    count = len(pairs)
    mean = statistics.fmean(differences) if count else None
    median = statistics.median(differences) if count else None
    sd = statistics.stdev(differences) if count > 1 else None
    positive = sum(d > 0 for d in differences)
    negative = sum(d < 0 for d in differences)
    zero = count - positive - negative
    x = [r["baseline"] for r in pairs]
    y = [r["treatment"] for r in pairs]
    correlation = None
    if count > 1 and len(set(x)) > 1 and len(set(y)) > 1:
        # Scaling avoids underflow in correlation for nearly constant shares.
        xmin, xmax = min(x), max(x)
        ymin, ymax = min(y), max(y)
        xs = [(v - xmin) / (xmax - xmin) for v in x]
        ys = [(v - ymin) / (ymax - ymin) for v in y]
        correlation = max(-1.0, min(1.0, statistics.correlation(xs, ys)))
    return {
        "format_version": 1,
        "baseline_index": baseline_index,
        "treatment_index": treatment_index,
        "total": len(rows),
        "valid_pairs": count,
        "excluded_pairs": len(rows) - count,
        "baseline_missing": sum(r["baseline"] is None for r in rows),
        "treatment_missing": sum(r["treatment"] is None for r in rows),
        "both_missing": sum(
            r["baseline"] is None and r["treatment"] is None for r in rows
        ),
        "baseline_mean": statistics.fmean(x) if count else None,
        "treatment_mean": statistics.fmean(y) if count else None,
        "mean_difference": mean,
        "median_difference": median,
        "minimum_difference": min(differences) if count else None,
        "maximum_difference": max(differences) if count else None,
        "first_quartile_difference": _quantile(sorted_diff, 0.25) if count else None,
        "third_quartile_difference": _quantile(sorted_diff, 0.75) if count else None,
        "difference_sample_stddev": sd,
        "difference_standard_error": sd / math.sqrt(count) if sd is not None else None,
        "difference_median_absolute_deviation": (
            statistics.median(abs(d - median) for d in differences) if count else None
        ),
        "mean_absolute_difference": (
            statistics.fmean(abs(d) for d in differences) if count else None
        ),
        "root_mean_square_difference": (
            math.sqrt(statistics.fmean(d * d for d in differences)) if count else None
        ),
        "treatment_higher": positive,
        "treatment_lower": negative,
        "equal": zero,
        "higher_fraction": positive / count if count else None,
        "paired_correlation": correlation,
    }


def write_rows(holdout, baseline_index, treatment_index, output):
    rows = paired_rows(holdout, baseline_index, treatment_index)
    writer = csv.DictWriter(
        output,
        fieldnames=("seed", "baseline", "treatment", "difference"),
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("report", "csv"):
        raise SystemExit(
            "usage: python -m tools.experiment.holdout_diagnostics report|csv"
        )
    data = load_json(sys.stdin)
    args = (data["holdout"], data["baseline_index"], data["treatment_index"])
    if sys.argv[1] == "csv":
        write_rows(*args, sys.stdout)
    else:
        json.dump(report(*args), sys.stdout, indent=2, allow_nan=False)
        sys.stdout.write("\n")


if __name__ == "__main__":
    main()
