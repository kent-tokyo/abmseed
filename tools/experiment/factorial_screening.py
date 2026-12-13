"""Full-factorial Schelling screening with paired simulation seeds.

Effects are descriptive differences across the selected discrete levels.
The design does not establish statistical significance or empirical validity.
"""

import copy
import csv
import json
import math
import platform
import random
import sys

import abmseed
from . import sobol_sensitivity as common
from .digest import canonical, load_json, verify, wrap

_NAMES = ("density", "threshold")


def design(axes):
    if not isinstance(axes, dict) or set(axes) != set(_NAMES):
        raise ValueError("axes must contain density and threshold")
    clean = {}
    for name in _NAMES:
        values = axes[name]
        if (
            not isinstance(values, list)
            or not values
            or any(type(v) is not int or not 0 <= v <= 100 for v in values)
        ):
            raise ValueError("axis values must be nonempty integer percentages")
        if len(set(values)) != len(values):
            raise ValueError("axis values must be distinct")
        clean[name] = list(values)
    points = [
        {"density": d, "threshold": t}
        for d in clean["density"]
        for t in clean["threshold"]
    ]
    return wrap(
        {
            "format_version": 1,
            "kind": "factorial-design",
            "axes": clean,
            "points": points,
        }
    )


def check_design(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "axes", "points"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "factorial-design"
    ):
        raise ValueError("invalid factorial design")
    if canonical(design(value["axes"])) != canonical(record):
        raise ValueError("factorial design differs")
    return value


def run(design_record, config):
    plan = check_design(design_record)
    config = common._config(config)
    rows = []
    for point in plan["points"]:
        values = []
        for seed in config["seeds"]:
            model = abmseed.Schelling(
                config["width"],
                config["height"],
                point["density"],
                point["threshold"],
                int(seed),
            )
            values.append(model.step(config["steps"])[config["metric"]])
        mean = (
            math.fsum(values) / len(values)
            if all(v is not None for v in values)
            else None
        )
        rows.append({"point": copy.deepcopy(point), "values": values, "mean": mean})
    return wrap(
        {
            "format_version": 1,
            "kind": "factorial-screening",
            "engine_version": abmseed.__version__,
            "design": design_record,
            "config": config,
            "rows": rows,
            "simulations": len(rows) * len(config["seeds"]),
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
        "rows",
        "simulations",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "factorial-screening"
    ):
        raise ValueError("invalid factorial record")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["design"], value["config"])) != canonical(record):
        raise ValueError("factorial replay differs")
    return value


def rows(record):
    return check(record)["rows"]


def cell(record, density, threshold):
    value = check(record)
    if type(density) is not int or type(threshold) is not int:
        raise ValueError("parameter values must be integers")
    found = [
        row
        for row in value["rows"]
        if row["point"] == {"density": density, "threshold": threshold}
    ]
    if not found:
        raise ValueError("parameter pair not present")
    return found[0]


def matrix(record):
    value = check(record)
    axes = verify(value["design"])["axes"]
    width = len(axes["threshold"])
    return {
        "density": axes["density"],
        "threshold": axes["threshold"],
        "means": [
            [r["mean"] for r in value["rows"][i : i + width]]
            for i in range(0, len(value["rows"]), width)
        ],
    }


def grand_mean(record):
    values = [row["mean"] for row in rows(record)]
    return (
        math.fsum(values) / len(values) if all(v is not None for v in values) else None
    )


def marginal(record, parameter):
    if parameter not in _NAMES:
        raise ValueError("invalid parameter")
    value = check(record)
    axes = verify(value["design"])["axes"]
    result = []
    for level in axes[parameter]:
        group = [
            row["mean"] for row in value["rows"] if row["point"][parameter] == level
        ]
        valid = sum(v is not None for v in group)
        result.append(
            {
                "parameter": parameter,
                "level": level,
                "total": len(group),
                "valid": valid,
                "mean": math.fsum(group) / len(group) if valid == len(group) else None,
            }
        )
    return result


def interactions(record):
    value = check(record)
    plan = verify(value["design"])
    result = []
    all_values = [row["mean"] for row in value["rows"]]
    if all(v is not None for v in all_values):
        grand = math.fsum(all_values) / len(all_values)
        dmean = {
            d: math.fsum(
                row["mean"] for row in value["rows"] if row["point"]["density"] == d
            )
            / len(plan["axes"]["threshold"])
            for d in plan["axes"]["density"]
        }
        tmean = {
            t: math.fsum(
                row["mean"] for row in value["rows"] if row["point"]["threshold"] == t
            )
            / len(plan["axes"]["density"])
            for t in plan["axes"]["threshold"]
        }
    else:
        grand = None
        dmean = {}
        tmean = {}
    for row in value["rows"]:
        d, t = row["point"]["density"], row["point"]["threshold"]
        effect = (
            row["mean"] - dmean[d] - tmean[t] + grand if grand is not None else None
        )
        result.append(
            {"density": d, "threshold": t, "mean": row["mean"], "interaction": effect}
        )
    return result


def rank(record, direction, limit):
    if direction not in ("min", "max"):
        raise ValueError("direction must be min or max")
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be positive")
    all_rows = rows(record)
    eligible = [row for row in all_rows if row["mean"] is not None]
    eligible.sort(key=lambda row: row["mean"], reverse=direction == "max")
    return {
        "direction": direction,
        "excluded": len(all_rows) - len(eligible),
        "ranked": eligible[:limit],
    }


def missing(record):
    return [row for row in rows(record) if row["mean"] is None]


def contrast(record, baseline, treatment):
    value = check(record)
    for point in (baseline, treatment):
        if (
            not isinstance(point, dict)
            or set(point) != set(_NAMES)
            or any(type(point[k]) is not int for k in _NAMES)
        ):
            raise ValueError("contrast points must contain integer parameters")
    selected = []
    for point in (baseline, treatment):
        matching = [row for row in value["rows"] if row["point"] == point]
        if not matching:
            raise ValueError("contrast point not present")
        selected.append(matching[0])
    result = []
    for seed, a, b in zip(
        value["config"]["seeds"], selected[0]["values"], selected[1]["values"]
    ):
        result.append(
            {
                "seed": seed,
                "baseline": a,
                "treatment": b,
                "difference": b - a if a is not None and b is not None else None,
            }
        )
    diffs = [row["difference"] for row in result if row["difference"] is not None]
    return {
        "baseline": baseline,
        "treatment": treatment,
        "metric": value["config"]["metric"],
        "pairs": result,
        "complete": len(diffs),
        "excluded": len(result) - len(diffs),
        "mean_difference": math.fsum(diffs) / len(diffs) if diffs else None,
    }


def bootstrap(record, baseline, treatment, seed, resamples, confidence):
    data = contrast(record, baseline, treatment)
    values = [r["difference"] for r in data["pairs"] if r["difference"] is not None]
    seed = common._u64(seed)
    if len(values) < 2:
        raise ValueError("at least two complete pairs are required")
    if type(resamples) is not int or resamples < 1:
        raise ValueError("resamples must be positive")
    if type(confidence) not in (int, float) or not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    rng = random.Random(int(seed))
    estimates = sorted(
        math.fsum(rng.choice(values) for _ in values) / len(values)
        for _ in range(resamples)
    )
    tail = (1 - confidence) / 2

    def quantile(p):
        return estimates[
            max(0, min(len(estimates) - 1, math.ceil(p * len(estimates)) - 1))
        ]

    return {
        "source_digest": record["digest"],
        "baseline": baseline,
        "treatment": treatment,
        "metric": data["metric"],
        "complete": len(values),
        "excluded": data["excluded"],
        "mean_difference": data["mean_difference"],
        "lower": quantile(tail),
        "upper": quantile(1 - tail),
        "seed": seed,
        "resamples": resamples,
        "confidence": confidence,
        "rng": "python-random-v1",
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
    }


def reevaluate(record, seeds):
    value = check(record)
    config = copy.deepcopy(value["config"])
    config["seeds"] = seeds
    updated = common._config(config)
    if set(updated["seeds"]) & set(value["config"]["seeds"]):
        raise ValueError("new seeds must be disjoint")
    return wrap(
        {
            "format_version": 1,
            "kind": "factorial-reevaluation",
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
        or value["kind"] != "factorial-reevaluation"
    ):
        raise ValueError("invalid reevaluation")
    result = verify(value["result"])
    if canonical(reevaluate(value["source"], result["config"]["seeds"])) != canonical(
        record
    ):
        raise ValueError("reevaluation replay differs")
    return value


def write_results(record, output):
    value = check(record)
    fields = ("density", "threshold", "seed", "value", "mean")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in value["rows"]:
        for seed, prediction in zip(value["config"]["seeds"], row["values"]):
            writer.writerow(
                {**row["point"], "seed": seed, "value": prediction, "mean": row["mean"]}
            )


def write_interactions(record, output):
    data = interactions(record)
    writer = csv.DictWriter(
        output,
        fieldnames=("density", "threshold", "mean", "interaction"),
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(data)


def write_marginal(record, parameter, output):
    data = marginal(record, parameter)
    writer = csv.DictWriter(
        output,
        fieldnames=("parameter", "level", "total", "valid", "mean"),
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(data)


def main():
    commands = (
        "design",
        "check-design",
        "run",
        "check",
        "rows",
        "cell",
        "matrix",
        "grand-mean",
        "marginal",
        "interactions",
        "rank",
        "missing",
        "contrast",
        "bootstrap",
        "reevaluate",
        "check-reevaluation",
        "results-csv",
        "interactions-csv",
        "marginal-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.factorial_screening COMMAND"
        )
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
    elif command == "rows":
        result = rows(data)
    elif command == "cell":
        result = cell(data["record"], data["density"], data["threshold"])
    elif command == "matrix":
        result = matrix(data)
    elif command == "grand-mean":
        result = grand_mean(data)
    elif command == "marginal":
        result = marginal(data["record"], data["parameter"])
    elif command == "interactions":
        result = interactions(data)
    elif command == "rank":
        result = rank(data["record"], data["direction"], data["limit"])
    elif command == "missing":
        result = missing(data)
    elif command == "contrast":
        result = contrast(data["record"], data["baseline"], data["treatment"])
    elif command == "bootstrap":
        result = bootstrap(
            *(
                data[k]
                for k in (
                    "record",
                    "baseline",
                    "treatment",
                    "seed",
                    "resamples",
                    "confidence",
                )
            )
        )
    elif command == "reevaluate":
        result = reevaluate(data["record"], data["seeds"])
    elif command == "check-reevaluation":
        result = check_reevaluation(data)
    elif command == "results-csv":
        write_results(data, sys.stdout)
        return
    elif command == "interactions-csv":
        write_interactions(data, sys.stdout)
        return
    else:
        write_marginal(data["record"], data["parameter"], sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
