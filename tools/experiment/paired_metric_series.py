"""Pair model-independent metric time series by explicit simulation seed.

Inputs are caller-supplied results. The digest detects changes; it does not
replay simulations or prove that matching seeds are comparable.
"""

import copy
import csv
import json
import math
import platform
import random
import re
import sys

from .digest import canonical, load_json, verify, wrap

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


def _name(value):
    if type(value) is not str or not _NAME.fullmatch(value):
        raise ValueError("invalid name")
    return value


def _u64(value):
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError("u64 text must be canonical")
    else:
        raise ValueError("expected a u64 integer or canonical decimal text")
    if not 0 <= number < 2**64:
        raise ValueError("value must fit in u64")
    return str(number)


def _numeric(value):
    if value is None:
        return None
    if type(value) not in (int, float):
        raise ValueError("metric must be finite or null")
    try:
        result = float(value)
    except OverflowError:
        raise ValueError("metric must be finite or null") from None
    if not math.isfinite(result) or (type(value) is int and int(result) != value):
        raise ValueError("metric cannot be represented exactly as f64")
    return result


def _series(items):
    if not isinstance(items, list) or not items:
        raise ValueError("replicas must be a nonempty array")
    result = []
    seen = set()
    expected_ticks = None
    expected_metrics = None
    for item in items:
        if not isinstance(item, dict) or set(item) != {"seed", "samples"}:
            raise ValueError("invalid replica fields")
        seed = _u64(item["seed"])
        if seed in seen:
            raise ValueError("replica seeds must be distinct")
        seen.add(seed)
        samples = item["samples"]
        if not isinstance(samples, list) or not samples:
            raise ValueError("samples must be nonempty")
        rows = []
        previous = -1
        for row in samples:
            if not isinstance(row, dict) or set(row) != {"tick", "metrics"}:
                raise ValueError("invalid sample fields")
            tick = _u64(row["tick"])
            if int(tick) <= previous:
                raise ValueError("sample ticks must increase")
            previous = int(tick)
            metrics = row["metrics"]
            if not isinstance(metrics, dict) or not metrics:
                raise ValueError("metrics must be nonempty")
            names = sorted(_name(k) for k in metrics)
            if expected_metrics is None:
                expected_metrics = names
            if names != expected_metrics:
                raise ValueError("metric names must match across samples")
            rows.append(
                {
                    "tick": tick,
                    "metrics": {name: _numeric(metrics[name]) for name in names},
                }
            )
        ticks = [row["tick"] for row in rows]
        if expected_ticks is None:
            expected_ticks = ticks
        if ticks != expected_ticks:
            raise ValueError("sample ticks must match across replicas")
        result.append({"seed": seed, "samples": rows})
    return result, expected_ticks, expected_metrics


def create(data):
    if not isinstance(data, dict) or set(data) != {
        "model",
        "baseline_label",
        "treatment_label",
        "baseline",
        "treatment",
    }:
        raise ValueError("invalid paired series fields")
    model, baseline_label, treatment_label = (
        _name(data[k]) for k in ("model", "baseline_label", "treatment_label")
    )
    left, ticks, metrics = _series(data["baseline"])
    right, right_ticks, right_metrics = _series(data["treatment"])
    if ticks != right_ticks or metrics != right_metrics:
        raise ValueError("conditions require matching ticks and metrics")
    by_seed = {item["seed"]: item for item in right}
    if set(by_seed) != {item["seed"] for item in left}:
        raise ValueError("conditions require matching seed sets")
    records = []
    for a in left:
        b = by_seed[a["seed"]]
        samples = []
        for x, y in zip(a["samples"], b["samples"]):
            for metric in metrics:
                u, v = x["metrics"][metric], y["metrics"][metric]
                if u is not None and v is not None and not math.isfinite(v - u):
                    raise ValueError("paired difference is not representable")
            samples.append(
                {"tick": x["tick"], "baseline": x["metrics"], "treatment": y["metrics"]}
            )
        records.append({"seed": a["seed"], "samples": samples})
    return wrap(
        {
            "format_version": 1,
            "kind": "paired-metric-series",
            "model": model,
            "baseline_label": baseline_label,
            "treatment_label": treatment_label,
            "ticks": ticks,
            "metrics": metrics,
            "records": records,
        }
    )


def inspect(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "model",
        "baseline_label",
        "treatment_label",
        "ticks",
        "metrics",
        "records",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "paired-metric-series"
    ):
        raise ValueError("invalid paired series")
    try:
        left = [
            {
                "seed": row["seed"],
                "samples": [
                    {"tick": s["tick"], "metrics": s["baseline"]}
                    for s in row["samples"]
                ],
            }
            for row in value["records"]
        ]
        right = [
            {
                "seed": row["seed"],
                "samples": [
                    {"tick": s["tick"], "metrics": s["treatment"]}
                    for s in row["samples"]
                ],
            }
            for row in value["records"]
        ]
        rebuilt = create(
            {
                "model": value["model"],
                "baseline_label": value["baseline_label"],
                "treatment_label": value["treatment_label"],
                "baseline": left,
                "treatment": right,
            }
        )
    except (KeyError, TypeError):
        raise ValueError("invalid paired series structure") from None
    if canonical(rebuilt) != canonical(record):
        raise ValueError("noncanonical paired series")
    return copy.deepcopy(value)


def _pair_rows(value, tick, metric):
    tick = _u64(tick)
    if tick not in value["ticks"] or metric not in value["metrics"]:
        raise ValueError("tick or metric not present")
    index = value["ticks"].index(tick)
    result = []
    for row in value["records"]:
        sample = row["samples"][index]
        a, b = sample["baseline"][metric], sample["treatment"][metric]
        result.append(
            {
                "seed": row["seed"],
                "tick": tick,
                "metric": metric,
                "baseline": a,
                "treatment": b,
                "difference": b - a if a is not None and b is not None else None,
            }
        )
    return result


def pairs(record, tick, metric):
    return _pair_rows(inspect(record), tick, metric)


def _mean(values):
    if not values:
        return None
    try:
        return math.fsum(values) / len(values)
    except OverflowError:
        origin = values[0]
        shifted = [v - origin for v in values]
        if all(math.isfinite(v) for v in shifted):
            scale = max(abs(v) for v in shifted)
            return origin + (
                math.fsum(v / scale for v in shifted) / len(values) * scale
                if scale
                else 0.0
            )
        scale = max(abs(v) for v in values)
        return math.fsum(v / scale for v in values) / len(values) * scale


def _midpoint(a, b):
    diff = b - a
    return a + diff / 2 if math.isfinite(diff) else a / 2 + b / 2


def _stddev(values):
    if len(values) < 2:
        return None
    shifted = [v - values[0] for v in values]
    if not all(math.isfinite(v) for v in shifted):
        shifted = values
    scale = max(abs(v) for v in shifted)
    if not scale:
        return 0.0
    scaled = [v / scale for v in shifted]
    mean = math.fsum(scaled) / len(scaled)
    result = (
        math.sqrt(math.fsum((v - mean) ** 2 for v in scaled) / (len(values) - 1))
        * scale
    )
    if not math.isfinite(result):
        raise ValueError("sample standard deviation is not representable")
    return result


def _correlation(x, y):
    if len(x) < 2 or len(set(x)) < 2 or len(set(y)) < 2:
        return None

    def scale(values):
        origin = values[0]
        shifted = [v - origin for v in values]
        if not all(math.isfinite(v) for v in shifted):
            largest = max(abs(v) for v in values)
            shifted = [v / largest for v in values]
        extent = max(abs(v) for v in shifted)
        return [v / extent for v in shifted]

    a, b = scale(x), scale(y)
    ma = math.fsum(a) / len(a)
    mb = math.fsum(b) / len(b)
    dx = [v - ma for v in a]
    dy = [v - mb for v in b]
    den = math.sqrt(math.fsum(v * v for v in dx)) * math.sqrt(
        math.fsum(v * v for v in dy)
    )
    return (
        max(-1.0, min(1.0, math.fsum(x * y for x, y in zip(dx, dy)) / den))
        if den
        else None
    )


def _summarize_rows(rows, tick, metric):
    complete = [r for r in rows if r["difference"] is not None]
    a = [r["baseline"] for r in complete]
    b = [r["treatment"] for r in complete]
    d = [r["difference"] for r in complete]
    ordered = sorted(d)
    n = len(d)
    mean = _mean(d)
    std = _stddev(d)
    median = (
        ordered[n // 2]
        if n % 2
        else _midpoint(ordered[n // 2 - 1], ordered[n // 2]) if n else None
    )
    effect = mean / std if std not in (None, 0.0) else None
    if effect is not None and not math.isfinite(effect):
        raise ValueError("paired effect is not representable")
    return {
        "tick": _u64(tick),
        "metric": metric,
        "total": len(rows),
        "complete": n,
        "excluded": len(rows) - n,
        "baseline_missing": sum(r["baseline"] is None for r in rows),
        "treatment_missing": sum(r["treatment"] is None for r in rows),
        "both_missing": sum(
            r["baseline"] is None and r["treatment"] is None for r in rows
        ),
        "baseline_mean": _mean(a),
        "treatment_mean": _mean(b),
        "mean_difference": mean,
        "median_difference": median,
        "minimum_difference": min(d) if d else None,
        "maximum_difference": max(d) if d else None,
        "sample_stddev": std,
        "standard_error": std / math.sqrt(n) if std is not None else None,
        "paired_effect_size": effect,
        "paired_correlation": _correlation(a, b),
        "higher": sum(v > 0 for v in d),
        "lower": sum(v < 0 for v in d),
        "equal": sum(v == 0 for v in d),
    }


def summarize(record, tick, metric):
    return _summarize_rows(pairs(record, tick, metric), tick, metric)


def summary_series(record, metric):
    value = inspect(record)
    if metric not in value["metrics"]:
        raise ValueError("metric not present")
    return [
        _summarize_rows(_pair_rows(value, tick, metric), tick, metric)
        for tick in value["ticks"]
    ]


def seed_series(record, seed, metric):
    value = inspect(record)
    seed = _u64(seed)
    if metric not in value["metrics"] or seed not in [
        r["seed"] for r in value["records"]
    ]:
        raise ValueError("seed or metric not present")
    return [
        next(r for r in _pair_rows(value, tick, metric) if r["seed"] == seed)
        for tick in value["ticks"]
    ]


def bootstrap(record, tick, metric, seed, resamples, confidence):
    rows = pairs(record, tick, metric)
    values = [r["difference"] for r in rows if r["difference"] is not None]
    seed = _u64(seed)
    if len(values) < 2:
        raise ValueError("at least two complete pairs are required")
    if type(resamples) is not int or resamples < 1:
        raise ValueError("resamples must be positive")
    if type(confidence) not in (int, float) or not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    rng = random.Random(int(seed))
    estimates = sorted(
        _mean([rng.choice(values) for _ in values]) for _ in range(resamples)
    )
    tail = (1 - confidence) / 2

    def quantile(p):
        return estimates[
            max(0, min(len(estimates) - 1, math.ceil(p * len(estimates)) - 1))
        ]

    return {
        "source_digest": record["digest"],
        "tick": _u64(tick),
        "metric": metric,
        "complete": len(values),
        "excluded": len(rows) - len(values),
        "mean_difference": _mean(values),
        "lower": quantile(tail),
        "upper": quantile(1 - tail),
        "confidence": confidence,
        "resamples": resamples,
        "seed": seed,
        "rng": "python-random-v1",
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
    }


def write_pairs(record, output):
    value = inspect(record)
    fields = ("seed", "tick", "metric", "baseline", "treatment", "difference")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for tick in value["ticks"]:
        for metric in value["metrics"]:
            writer.writerows(_pair_rows(value, tick, metric))


def write_summaries(record, output):
    value = inspect(record)
    rows = [
        _summarize_rows(_pair_rows(value, tick, metric), tick, metric)
        for tick in value["ticks"]
        for metric in value["metrics"]
    ]
    fields = tuple(rows[0])
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    commands = (
        "create",
        "inspect",
        "pairs",
        "summary",
        "summary-series",
        "seed-series",
        "bootstrap",
        "pairs-csv",
        "summaries-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.paired_metric_series COMMAND"
        )
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "create":
        result = create(data)
    elif command == "inspect":
        result = inspect(data)
    elif command == "pairs":
        result = pairs(data["record"], data["tick"], data["metric"])
    elif command == "summary":
        result = summarize(data["record"], data["tick"], data["metric"])
    elif command == "summary-series":
        result = summary_series(data["record"], data["metric"])
    elif command == "seed-series":
        result = seed_series(data["record"], data["seed"], data["metric"])
    elif command == "bootstrap":
        result = bootstrap(
            *(
                data[k]
                for k in ("record", "tick", "metric", "seed", "resamples", "confidence")
            )
        )
    elif command == "pairs-csv":
        write_pairs(data, sys.stdout)
        return
    else:
        write_summaries(data, sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
