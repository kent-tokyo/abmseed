"""Morris elementary-effects screening for Schelling experiments.

Trajectories use a reproducible, even-level integer grid. Effects use normalized
parameter changes, and responses average identical simulation seeds per point.
"""

import copy
import csv
import json
import math
import platform
import random
import statistics
import sys

import abmseed
from . import sobol_sensitivity as common
from .digest import canonical, load_json, verify, wrap
from .paired_metric_series import _mean
from .validation import bootstrap_budget

_NAMES = ("density", "threshold")


def _spec(spec):
    if not isinstance(spec, dict) or set(spec) != {
        "trajectories",
        "levels",
        "seed",
        "bounds",
    }:
        raise ValueError("invalid Morris design fields")
    count, levels = spec["trajectories"], spec["levels"]
    if type(count) is not int or count < 2:
        raise ValueError("trajectories must be at least two")
    if type(levels) is not int or not 4 <= levels <= 100 or levels % 2:
        raise ValueError("levels must be an even integer from 4 to 100")
    bounds = spec["bounds"]
    if not isinstance(bounds, dict) or set(bounds) != set(_NAMES):
        raise ValueError("bounds must contain density and threshold")
    clean = {}
    for name in _NAMES:
        pair = bounds[name]
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or any(type(v) is not int for v in pair)
            or not 0 <= pair[0] < pair[1] <= 100
        ):
            raise ValueError("bounds must be increasing integer percentages")
        if (pair[1] - pair[0]) % (levels - 1):
            raise ValueError("each bound span must be divisible by levels minus one")
        clean[name] = list(pair)
    return {
        "trajectories": count,
        "levels": levels,
        "seed": common._u64(spec["seed"]),
        "bounds": clean,
    }


def design(spec):
    spec = _spec(spec)
    levels = spec["levels"]
    jump = levels // 2
    rng = random.Random(int(spec["seed"]))
    result = []
    for _ in range(spec["trajectories"]):
        indices = {}
        directions = {}
        for name in _NAMES:
            direction = 1 if rng.randrange(2) else -1
            indices[name] = rng.randrange(levels - jump) + (
                jump if direction < 0 else 0
            )
            directions[name] = direction
        order = list(_NAMES)
        rng.shuffle(order)

        def point():
            return {
                name: spec["bounds"][name][0]
                + indices[name]
                * ((spec["bounds"][name][1] - spec["bounds"][name][0]) // (levels - 1))
                for name in _NAMES
            }

        points = [point()]
        for name in order:
            indices[name] += directions[name] * jump
            points.append(point())
        result.append({"changes": order, "points": points})
    return wrap(
        {
            "format_version": 1,
            "kind": "morris-integer-design",
            "specification": spec,
            "rng": "python-random-v1",
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
            "trajectories": result,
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
        "trajectories",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "morris-integer-design"
    ):
        raise ValueError("invalid Morris design")
    if (
        value["python_implementation"] != platform.python_implementation()
        or value["python_version"] != platform.python_version()
    ):
        raise ValueError("Python runtime differs from design")
    if canonical(design(value["specification"])) != canonical(record):
        raise ValueError("design replay differs")
    return value


def summarize(effects):
    if not isinstance(effects, dict) or set(effects) != set(_NAMES):
        raise ValueError("effects must contain both parameters")
    if any(
        not isinstance(effects[n], list) or len(effects[n]) < 2 for n in _NAMES
    ) or len(effects["density"]) != len(effects["threshold"]):
        raise ValueError("effects must have equal lengths of at least two")
    result = {}
    for name in _NAMES:
        values = effects[name]
        for v in values:
            if type(v) not in (int, float):
                raise ValueError("effects must be finite")
            try:
                if not math.isfinite(v):
                    raise ValueError("effects must be finite")
            except OverflowError:
                raise ValueError("effects must be finite") from None
        try:
            mean = _mean(values)
            magnitude = _mean([abs(v) for v in values])
            sigma = statistics.stdev(values)
        except (OverflowError, ValueError):
            raise ValueError("effect statistics are not representable") from None
        if not all(math.isfinite(v) for v in (mean, magnitude, sigma)):
            raise ValueError("effect statistics are not representable")
        result[name] = {"mu": mean, "mu_star": magnitude, "sigma": sigma}
    return result


def effects(design_record, responses):
    plan = check_design(design_record)
    trajectories = plan["trajectories"]
    bounds = plan["specification"]["bounds"]
    if not isinstance(responses, list) or len(responses) != len(trajectories):
        raise ValueError("response trajectory count differs")
    result = {name: [] for name in _NAMES}
    for trajectory, values in zip(trajectories, responses):
        if not isinstance(values, list) or len(values) != len(_NAMES) + 1:
            raise ValueError("each response trajectory needs three values")
        for value in values:
            if type(value) not in (int, float):
                raise ValueError("responses must be finite")
            try:
                if not math.isfinite(value):
                    raise ValueError("responses must be finite")
            except OverflowError:
                raise ValueError("responses must be finite") from None
        for i, name in enumerate(trajectory["changes"]):
            span = bounds[name][1] - bounds[name][0]
            delta = (
                trajectory["points"][i + 1][name] - trajectory["points"][i][name]
            ) / span
            try:
                effect = (values[i + 1] - values[i]) / delta
            except OverflowError:
                raise ValueError("elementary effect is not representable") from None
            if not math.isfinite(effect):
                raise ValueError("elementary effect is not representable")
            result[name].append(effect)
    summarize(result)
    return result


def run(design_record, config):
    plan = check_design(design_record)
    config = common._config(config)
    cache = {}
    outputs = []
    for trajectory in plan["trajectories"]:
        rows = []
        for point in trajectory["points"]:
            key = (point["density"], point["threshold"])
            if key not in cache:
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
                cache[key] = values
            values = cache[key]
            rows.append(
                {"values": list(values), "mean": math.fsum(values) / len(values)}
            )
        outputs.append(rows)
    effect_values = effects(
        design_record, [[row["mean"] for row in trajectory] for trajectory in outputs]
    )
    return wrap(
        {
            "format_version": 1,
            "kind": "morris-sensitivity-run",
            "engine_version": abmseed.__version__,
            "design": design_record,
            "config": config,
            "outputs": outputs,
            "unique_parameter_pairs": len(cache),
            "simulations": len(cache) * len(config["seeds"]),
            "effects": effect_values,
            "summary": summarize(effect_values),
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
        "effects",
        "summary",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "morris-sensitivity-run"
    ):
        raise ValueError("invalid Morris record")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["design"], value["config"])) != canonical(record):
        raise ValueError("Morris replay differs")
    return value


def bootstrap(record, seed, resamples, confidence):
    bootstrap_budget(resamples, 0)
    value = check(record)
    seed = common._u64(seed)
    if type(confidence) not in (int, float) or not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    rng = random.Random(int(seed))
    effect_values = value["effects"]
    n = len(effect_values["density"])
    bootstrap_budget(resamples, n)
    estimates = {name: [] for name in _NAMES}
    for _ in range(resamples):
        indices = [rng.randrange(n) for _ in range(n)]
        for name in _NAMES:
            estimates[name].append(
                _mean([abs(effect_values[name][i]) for i in indices])
            )
    tail = (1 - confidence) / 2

    def bounds(values):
        values.sort()

        def quantile(p):
            return values[max(0, min(len(values) - 1, math.ceil(p * len(values)) - 1))]

        return {"lower": quantile(tail), "upper": quantile(1 - tail)}

    return {
        "source_digest": record["digest"],
        "seed": seed,
        "resamples": resamples,
        "confidence": confidence,
        "rng": "python-random-v1",
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "mu_star_intervals": {name: bounds(estimates[name]) for name in _NAMES},
    }


def reevaluate(record, seeds):
    value = check(record)
    config = copy.deepcopy(value["config"])
    config["seeds"] = seeds
    updated = common._config(config)
    if set(updated["seeds"]) & set(value["config"]["seeds"]):
        raise ValueError("new seeds must be disjoint from original seeds")
    return wrap(
        {
            "format_version": 1,
            "kind": "morris-sensitivity-reevaluation",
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
        or value["kind"] != "morris-sensitivity-reevaluation"
    ):
        raise ValueError("invalid Morris reevaluation")
    result = verify(value["result"])
    if canonical(reevaluate(value["source"], result["config"]["seeds"])) != canonical(
        record
    ):
        raise ValueError("reevaluation replay differs")
    return value


def write_design(record, output):
    value = check_design(record)
    fields = ("trajectory", "point", "density", "threshold", "changed_parameter")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for i, trajectory in enumerate(value["trajectories"]):
        for j, point in enumerate(trajectory["points"]):
            writer.writerow(
                {
                    "trajectory": i,
                    "point": j,
                    **point,
                    "changed_parameter": trajectory["changes"][j - 1] if j else None,
                }
            )


def write_samples(record, output):
    value = check(record)
    plan = verify(value["design"])
    fields = ("trajectory", "point", "density", "threshold", "seed", "value")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for i, (trajectory, output_rows) in enumerate(
        zip(plan["trajectories"], value["outputs"])
    ):
        for j, (point, row) in enumerate(zip(trajectory["points"], output_rows)):
            for seed, prediction in zip(value["config"]["seeds"], row["values"]):
                writer.writerow(
                    {
                        "trajectory": i,
                        "point": j,
                        **point,
                        "seed": seed,
                        "value": prediction,
                    }
                )


def write_effects(record, output):
    value = check(record)
    fields = ("trajectory", "parameter", "effect")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for name in _NAMES:
        for i, effect in enumerate(value["effects"][name]):
            writer.writerow({"trajectory": i, "parameter": name, "effect": effect})


def write_summary(record, output):
    value = check(record)
    fields = ("parameter", "mu", "mu_star", "sigma")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for name in _NAMES:
        writer.writerow({"parameter": name, **value["summary"][name]})


def main():
    commands = (
        "design",
        "check-design",
        "run",
        "check",
        "bootstrap",
        "reevaluate",
        "check-reevaluation",
        "design-csv",
        "samples-csv",
        "effects-csv",
        "summary-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit("usage: python -m tools.experiment.morris_sensitivity COMMAND")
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
    elif command == "design-csv":
        write_design(data, sys.stdout)
        return
    elif command == "samples-csv":
        write_samples(data, sys.stdout)
        return
    elif command == "effects-csv":
        write_effects(data, sys.stdout)
        return
    else:
        write_summary(data, sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
