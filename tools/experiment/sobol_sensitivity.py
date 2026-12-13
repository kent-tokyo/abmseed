"""Variance-based sensitivity for Schelling experiments.

Use independent uniform integer inputs and IID pick-freeze sampling. The
model output is averaged over the same explicit seeds at every design point.
Indices describe this finite-seed mean, not intrinsic simulation noise.
"""

import copy
import csv
from fractions import Fraction
import json
import math
import platform
import random
import sys

import abmseed
from .digest import canonical, load_json, verify, wrap
from .validation import bootstrap_budget

_NAMES = ("density", "threshold")
_METRICS = {"same_neighbor_share", "population", "unhappy_count", "moves"}


def _u64(value):
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError("seed must be canonical decimal text")
    else:
        raise ValueError("seed must be an integer or canonical decimal text")
    if not 0 <= number < 2**64:
        raise ValueError("seed must fit in u64")
    return str(number)


def _design_spec(spec):
    if not isinstance(spec, dict) or set(spec) != {"samples", "seed", "bounds"}:
        raise ValueError("invalid design specification")
    samples = spec["samples"]
    if type(samples) is not int or samples < 2:
        raise ValueError("samples must be an integer of at least two")
    bounds = spec["bounds"]
    if not isinstance(bounds, dict) or set(bounds) != set(_NAMES):
        raise ValueError("bounds must contain density and threshold")
    clean = {}
    for name in _NAMES:
        value = bounds[name]
        if (
            not isinstance(value, list)
            or len(value) != 2
            or any(type(v) is not int for v in value)
            or not 0 <= value[0] <= value[1] <= 100
        ):
            raise ValueError("bounds must be inclusive integer percentages")
        clean[name] = list(value)
    return {"samples": samples, "seed": _u64(spec["seed"]), "bounds": clean}


def design(spec):
    spec = _design_spec(spec)
    rng = random.Random(int(spec["seed"]))

    def point():
        return {name: rng.randint(*spec["bounds"][name]) for name in _NAMES}

    pairs = []
    for _ in range(spec["samples"]):
        a, b = point(), point()
        pairs.append(
            {
                "a": a,
                "b": b,
                "ab_density": {"density": b["density"], "threshold": a["threshold"]},
                "ab_threshold": {"density": a["density"], "threshold": b["threshold"]},
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "iid-pick-freeze-design",
            "specification": spec,
            "rng": "python-random-v1",
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
            "pairs": pairs,
        }
    )


def check_design(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "specification",
        "rng",
        "python_implementation",
        "python_version",
        "pairs",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "iid-pick-freeze-design"
    ):
        raise ValueError("invalid sensitivity design")
    if (
        value["python_implementation"] != platform.python_implementation()
        or value["python_version"] != platform.python_version()
    ):
        raise ValueError("Python runtime differs from design")
    if canonical(design(value["specification"])) != canonical(record):
        raise ValueError("design replay differs")
    return value


def _config(config):
    if not isinstance(config, dict) or set(config) != {
        "width",
        "height",
        "steps",
        "metric",
        "seeds",
    }:
        raise ValueError("invalid model configuration")
    width, height, steps, metric = (
        config[k] for k in ("width", "height", "steps", "metric")
    )
    if (
        type(width) is not int
        or type(height) is not int
        or width < 3
        or height < 3
        or width * height > 4_194_304
    ):
        raise ValueError("invalid grid dimensions")
    if type(steps) is not int or not 0 <= steps <= 2**32 - 1:
        raise ValueError("steps must fit in u32")
    if type(metric) is not str or metric not in _METRICS:
        raise ValueError("unsupported model metric")
    if not isinstance(config["seeds"], list) or not config["seeds"]:
        raise ValueError("seeds must be nonempty")
    seeds = [_u64(seed) for seed in config["seeds"]]
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be distinct")
    return {
        "width": width,
        "height": height,
        "steps": steps,
        "metric": metric,
        "seeds": seeds,
    }


def _exact_estimate(a, b, ab_density, ab_threshold):
    """Fallback for underflow-prone normalized products, using exact f64 ratios."""
    if len(a) > 10_000:
        raise ValueError("exact sensitivity fallback exceeds work limit")
    aa, bb, dd, tt = [[Fraction(v) for v in row] for row in (a, b, ab_density, ab_threshold)]
    count = len(aa)
    center = sum(aa + bb, Fraction(0)) / (2 * count)
    variance = sum(((v-center)**2 for v in aa + bb), Fraction(0)) / (2 * count)
    def represent(value):
        try:
            result = float(value)
        except OverflowError:
            raise ValueError("sensitivity result is not representable") from None
        if not math.isfinite(result) or (value and result == 0):
            raise ValueError("sensitivity result is not representable")
        return result
    if not variance:
        return {"variance":0.0, "density":{"first":None,"total":None},
                "threshold":{"first":None,"total":None}}
    result = {"variance":represent(variance)}
    for name, hybrid in zip(_NAMES, (dd,tt)):
        first = sum(((bv-center)*(hv-av) for av,bv,hv in zip(aa,bb,hybrid)),Fraction(0)) / count / variance
        total = sum(((av-hv)**2 for av,hv in zip(aa,hybrid)),Fraction(0)) / (2 * count) / variance
        result[name] = {"first":represent(first), "total":represent(total)}
    return result


def estimate(a, b, ab_density, ab_threshold):
    arrays = (a, b, ab_density, ab_threshold)
    if (
        any(not isinstance(row, list) for row in arrays)
        or len(a) < 2
        or any(len(row) != len(a) for row in arrays)
    ):
        raise ValueError("all output arrays must have the same length of at least two")
    for row in arrays:
        for value in row:
            if type(value) not in (int, float):
                raise ValueError("outputs must be finite numbers")
            try:
                if not math.isfinite(value):
                    raise ValueError("outputs must be finite numbers")
            except OverflowError:
                raise ValueError("outputs must be finite numbers") from None
    # Subtract an observed anchor first to preserve small differences on large offsets.
    try:
        shifted = [[float(v - a[0]) for v in row] for row in arrays]
    except OverflowError:
        raise ValueError("output differences are not representable") from None
    if any(not math.isfinite(v) for row in shifted for v in row):
        raise ValueError("output differences are not representable")
    scale = max(abs(v) for row in shifted for v in row)
    if scale == 0:
        return {
            "variance": 0.0,
            "density": {"first": None, "total": None},
            "threshold": {"first": None, "total": None},
        }
    normalized = [[v / scale for v in row] for row in shifted]
    aa, bb, dd, tt = normalized
    mean = math.fsum(aa + bb) / (2 * len(a))
    variance_scaled = math.fsum((v - mean) ** 2 for v in aa + bb) / (2 * len(a))
    if variance_scaled == 0 and any(value != a[0] for row in (a, b) for value in row):
        return _exact_estimate(a, b, ab_density, ab_threshold)
    variance = variance_scaled * scale * scale
    if not math.isfinite(variance) or (variance_scaled > 0 and variance == 0):
        raise ValueError("output variance is not representable")
    result = {"variance": variance}
    # A normalized difference or its product can vanish while the final
    # sensitivity ratio is still representable. Recompute such cases exactly.
    for original, hybrid in ((ab_density, dd), (ab_threshold, tt)):
        for av, bv, hv, original_a, original_h in zip(aa, bb, hybrid, a, original):
            difference = hv - av
            factor = bv - mean
            if ((original_a != original_h and difference == 0)
                    or (difference != 0 and difference * difference == 0)
                    or (factor != 0 and difference != 0 and factor * difference == 0)):
                return _exact_estimate(a, b, ab_density, ab_threshold)
    for name, hybrid in zip(_NAMES, (dd, tt)):
        if variance_scaled == 0:
            result[name] = {"first": None, "total": None}
        else:
            first = (
                math.fsum((bv - mean) * (hv - av) for av, bv, hv in zip(aa, bb, hybrid))
                / len(a)
                / variance_scaled
            )
            total = (
                math.fsum((av - hv) ** 2 for av, hv in zip(aa, hybrid))
                / (2 * len(a))
                / variance_scaled
            )
            if not math.isfinite(first) or not math.isfinite(total):
                raise ValueError("sensitivity index is not representable")
            result[name] = {"first": first, "total": total}
    return result


def run(design_record, config):
    plan = check_design(design_record)
    config = _config(config)
    cache = {}
    outputs = []
    for pair in plan["pairs"]:
        result = {}
        for key in ("a", "b", "ab_density", "ab_threshold"):
            point = pair[key]
            cache_key = (point["density"], point["threshold"])
            if cache_key not in cache:
                values = []
                for seed in config["seeds"]:
                    model = abmseed.Schelling(
                        config["width"],
                        config["height"],
                        point["density"],
                        point["threshold"],
                        int(seed),
                    )
                    value = model.step(config["steps"])[config["metric"]]
                    if value is None:
                        raise ValueError(
                            "metric is undefined for a design point and seed"
                        )
                    values.append(value)
                cache[cache_key] = values
            values = cache[cache_key]
            result[key] = {
                "values": list(values),
                "mean": math.fsum(values) / len(values),
            }
        outputs.append(result)
    index = estimate(
        *[
            [row[k]["mean"] for row in outputs]
            for k in ("a", "b", "ab_density", "ab_threshold")
        ]
    )
    return wrap(
        {
            "format_version": 1,
            "kind": "sobol-sensitivity-run",
            "engine_version": abmseed.__version__,
            "design": design_record,
            "config": config,
            "outputs": outputs,
            "unique_parameter_pairs": len(cache),
            "simulations": len(cache) * len(config["seeds"]),
            "indices": index,
        }
    )


def check(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "engine_version",
        "design",
        "config",
        "outputs",
        "unique_parameter_pairs",
        "simulations",
        "indices",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "sobol-sensitivity-run"
    ):
        raise ValueError("invalid sensitivity record")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["design"], value["config"])) != canonical(record):
        raise ValueError("sensitivity replay differs")
    return value


def bootstrap(record, seed, resamples, confidence):
    bootstrap_budget(resamples, 0)
    value = check(record)
    seed = _u64(seed)
    if type(confidence) not in (float, int) or not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    rng = random.Random(int(seed))
    rows = value["outputs"]
    bootstrap_budget(resamples, len(rows))
    estimates = {name: {"first": [], "total": []} for name in _NAMES}
    for _ in range(resamples):
        sample = [rows[rng.randrange(len(rows))] for _ in rows]
        result = estimate(
            *[
                [r[k]["mean"] for r in sample]
                for k in ("a", "b", "ab_density", "ab_threshold")
            ]
        )
        for name in _NAMES:
            for metric in ("first", "total"):
                if result[name][metric] is not None:
                    estimates[name][metric].append(result[name][metric])
    tail = (1 - confidence) / 2

    def bounds(values):
        values.sort()
        if not values:
            return {"lower": None, "upper": None, "valid": 0}

        def quantile(p):
            return values[max(0, min(len(values) - 1, math.ceil(p * len(values)) - 1))]

        return {
            "lower": quantile(tail),
            "upper": quantile(1 - tail),
            "valid": len(values),
        }

    return {
        "source_digest": record["digest"],
        "seed": seed,
        "resamples": resamples,
        "confidence": confidence,
        "rng": "python-random-v1",
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "intervals": {
            name: {
                metric: bounds(estimates[name][metric]) for metric in ("first", "total")
            }
            for name in _NAMES
        },
    }


def reevaluate(record, seeds):
    value = check(record)
    config = copy.deepcopy(value["config"])
    config["seeds"] = seeds
    updated = _config(config)
    if set(updated["seeds"]) & set(value["config"]["seeds"]):
        raise ValueError("new seeds must be disjoint from original seeds")
    return wrap(
        {
            "format_version": 1,
            "kind": "sobol-sensitivity-reevaluation",
            "source": record,
            "result": run(value["design"], updated),
        }
    )


def check_reevaluation(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "source", "result"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "sobol-sensitivity-reevaluation"
    ):
        raise ValueError("invalid reevaluation record")
    result = verify(value["result"])
    if canonical(reevaluate(value["source"], result["config"]["seeds"])) != canonical(
        record
    ):
        raise ValueError("reevaluation replay differs")
    return value


def write_indices(record, output):
    value = check(record)
    writer = csv.DictWriter(
        output,
        fieldnames=("parameter", "first", "total", "variance"),
        lineterminator="\n",
    )
    writer.writeheader()
    for name in _NAMES:
        writer.writerow(
            {
                "parameter": name,
                **value["indices"][name],
                "variance": value["indices"]["variance"],
            }
        )


def write_samples(record, output):
    value = check(record)
    plan = verify(value["design"])
    fields = ("sample", "role", "density", "threshold", "seed", "value")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for index, (pair, result) in enumerate(zip(plan["pairs"], value["outputs"])):
        for role in ("a", "b", "ab_density", "ab_threshold"):
            for seed, prediction in zip(
                value["config"]["seeds"], result[role]["values"]
            ):
                writer.writerow(
                    {
                        "sample": index,
                        "role": role,
                        **pair[role],
                        "seed": seed,
                        "value": prediction,
                    }
                )


def main():
    commands = (
        "design",
        "check-design",
        "run",
        "check",
        "bootstrap",
        "reevaluate",
        "check-reevaluation",
        "indices-csv",
        "samples-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit("usage: python -m tools.experiment.sobol_sensitivity COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "design":
        result = design(data)
    elif command == "check-design":
        result = check_design(data)
    elif command == "run":
        result = run(data["design"], data["config"])
    elif command == "check":
        result = check(data)
    elif command == "bootstrap":
        result = bootstrap(
            data["run"], data["seed"], data["resamples"], data["confidence"]
        )
    elif command == "reevaluate":
        result = reevaluate(data["run"], data["seeds"])
    elif command == "check-reevaluation":
        result = check_reevaluation(data)
    elif command == "indices-csv":
        write_indices(data, sys.stdout)
        return
    else:
        write_samples(data, sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
