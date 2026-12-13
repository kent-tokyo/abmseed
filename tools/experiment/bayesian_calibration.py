"""Small discrete Bayesian calibration of a Schelling neighbor-share target.

A fixed-hyperparameter Gaussian process proposes unevaluated candidates using
expected improvement. Model outputs are averaged over explicit common seeds.
"""

import copy
import csv
import json
import math
import platform
import sys

import abmseed
from . import sobol_sensitivity as common
from .digest import canonical, load_json, verify, wrap


def _finite(value, name):
    if type(value) not in (int, float):
        raise ValueError(f"{name} must be finite")
    try:
        value = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be finite") from None
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def _point(point):
    if (
        not isinstance(point, dict)
        or set(point) != {"density", "threshold"}
        or any(
            type(point[k]) is not int or not 0 <= point[k] <= 100
            for k in ("density", "threshold")
        )
    ):
        raise ValueError("point must contain integer density and threshold percentages")
    return {"density": point["density"], "threshold": point["threshold"]}


def _spec(spec):
    fields = {
        "axes",
        "config",
        "target",
        "initial",
        "budget",
        "length_scale",
        "noise",
        "exploration",
    }
    if not isinstance(spec, dict) or set(spec) != fields:
        raise ValueError("invalid Bayesian calibration fields")
    axes = spec["axes"]
    if not isinstance(axes, dict) or set(axes) != {"density", "threshold"}:
        raise ValueError("axes must contain density and threshold")
    clean = {}
    for name in ("density", "threshold"):
        values = axes[name]
        if (
            not isinstance(values, list)
            or not values
            or any(type(v) is not int or not 0 <= v <= 100 for v in values)
            or len(set(values)) != len(values)
        ):
            raise ValueError("axis values must be distinct integer percentages")
        clean[name] = list(values)
    points = [
        {"density": d, "threshold": t}
        for d in clean["density"]
        for t in clean["threshold"]
    ]
    if len(points) > 1024:
        raise ValueError("candidate grid exceeds 1024 points")
    config = spec["config"]
    if not isinstance(config, dict) or set(config) != {
        "width",
        "height",
        "steps",
        "seeds",
    }:
        raise ValueError("invalid model configuration")
    normalized = common._config({**config, "metric": "same_neighbor_share"})
    normalized.pop("metric")
    target = _finite(spec["target"], "target")
    if not 0 <= target <= 1:
        raise ValueError("target must be between zero and one")
    budget = spec["budget"]
    if type(budget) is not int or not 1 <= budget <= min(40, len(points)):
        raise ValueError(
            "budget must be between one and the smaller of 40 or grid size"
        )
    if not isinstance(spec["initial"], list):
        raise ValueError("initial points must be an array")
    initial = [_point(p) for p in spec["initial"]]
    keys = [(p["density"], p["threshold"]) for p in initial]
    if (
        len(initial) > budget
        or len(set(keys)) != len(keys)
        or any(p not in points for p in initial)
    ):
        raise ValueError(
            "initial points must be distinct grid points within the budget"
        )
    length = _finite(spec["length_scale"], "length scale")
    noise = _finite(spec["noise"], "noise")
    exploration = _finite(spec["exploration"], "exploration")
    if not 1e-4 <= length <= 10 or not 1e-12 <= noise <= 1 or not 0 <= exploration <= 1:
        raise ValueError("Gaussian process parameters are out of range")
    return {
        "axes": clean,
        "config": normalized,
        "target": target,
        "initial": initial,
        "budget": budget,
        "length_scale": length,
        "noise": noise,
        "exploration": exploration,
    }


def _kernel(a, b, length):
    dx = (a["density"] - b["density"]) / 100 / length
    dy = (a["threshold"] - b["threshold"]) / 100 / length
    return math.exp(-0.5 * (dx * dx + dy * dy))


def _fit(observations, length, noise):
    n = len(observations)
    if not n:
        raise ValueError("at least one defined observation is required")
    points = [r["point"] for r in observations]
    scores = [r["score"] for r in observations]
    prior = math.fsum(scores) / n
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            entry = (
                _kernel(points[i], points[j], length)
                + (noise if i == j else 0.0)
                - math.fsum(lower[i][k] * lower[j][k] for k in range(j))
            )
            if i == j:
                if entry <= 0 or not math.isfinite(entry):
                    raise ValueError(
                        "Gaussian process covariance is not positive definite"
                    )
                lower[i][j] = math.sqrt(entry)
            else:
                lower[i][j] = entry / lower[j][j]
    centered = [score - prior for score in scores]
    forward = []
    for i in range(n):
        forward.append(
            (centered[i] - math.fsum(lower[i][k] * forward[k] for k in range(i)))
            / lower[i][i]
        )
    alpha = [0.0] * n
    for i in range(n - 1, -1, -1):
        alpha[i] = (
            forward[i] - math.fsum(lower[k][i] * alpha[k] for k in range(i + 1, n))
        ) / lower[i][i]
    return {
        "points": points,
        "lower": lower,
        "alpha": alpha,
        "prior": prior,
        "length_scale": length,
    }


def _predict(fit, point):
    kernel = [_kernel(point, p, fit["length_scale"]) for p in fit["points"]]
    mean = fit["prior"] + math.fsum(k * a for k, a in zip(kernel, fit["alpha"]))
    projected = []
    for i in range(len(kernel)):
        projected.append(
            (kernel[i] - math.fsum(fit["lower"][i][j] * projected[j] for j in range(i)))
            / fit["lower"][i][i]
        )
    variance = 1 - math.fsum(v * v for v in projected)
    if variance < -1e-10 or not math.isfinite(mean) or not math.isfinite(variance):
        raise ValueError("Gaussian process prediction is numerically invalid")
    return mean, math.sqrt(max(variance, 0.0))


def expected_improvement(mean, std, best, exploration):
    mean, std, best, exploration = (
        _finite(v, n)
        for v, n in (
            (mean, "mean"),
            (std, "std"),
            (best, "best"),
            (exploration, "exploration"),
        )
    )
    if std < 0 or exploration < 0:
        raise ValueError("standard deviation and exploration must be nonnegative")
    improvement = best - mean - exploration
    if not math.isfinite(improvement):
        raise ValueError("improvement is not representable")
    if std == 0:
        return max(improvement, 0.0)
    z = improvement / std
    if math.isinf(z):
        return max(improvement, 0.0)
    result = improvement * (0.5 * math.erfc(-z / math.sqrt(2))) + std * math.exp(
        -0.5 * z * z
    ) / math.sqrt(2 * math.pi)
    if not math.isfinite(result):
        raise ValueError("expected improvement is not representable")
    return max(result, 0.0)


def _score(point, spec, seeds):
    config = spec["config"]
    values = []
    for seed in seeds:
        model = abmseed.Schelling(
            config["width"],
            config["height"],
            point["density"],
            point["threshold"],
            int(seed),
        )
        values.append(model.step(config["steps"])["same_neighbor_share"])
    mean = (
        math.fsum(values) / len(values) if all(v is not None for v in values) else None
    )
    score = (
        math.fsum(abs(v - spec["target"]) for v in values) / len(values)
        if mean is not None
        else None
    )
    return {"values": values, "mean": mean, "score": score}


def _fit_history(history, spec):
    defined = [r for r in history if r["score"] is not None]
    return _fit(defined, spec["length_scale"], spec["noise"]) if defined else None


def run(specification):
    spec = _spec(specification)
    points = [
        {"density": d, "threshold": t}
        for d in spec["axes"]["density"]
        for t in spec["axes"]["threshold"]
    ]
    history = []
    used = set()
    for iteration in range(spec["budget"]):
        candidates = [p for p in points if (p["density"], p["threshold"]) not in used]
        proposal = {"mean": None, "std": None, "expected_improvement": None}
        if iteration < len(spec["initial"]):
            point = spec["initial"][iteration]
            reason = "initial"
        else:
            fit = _fit_history(history, spec)
            if fit is None:
                point = candidates[0]
                reason = "fallback"
            else:
                best = min(r["score"] for r in history if r["score"] is not None)
                options = []
                for candidate in candidates:
                    mean, std = _predict(fit, candidate)
                    ei = expected_improvement(mean, std, best, spec["exploration"])
                    options.append((ei, candidate, mean, std))
                ei, point, mean, std = max(options, key=lambda row: row[0])
                proposal = {"mean": mean, "std": std, "expected_improvement": ei}
                reason = "expected_improvement"
        used.add((point["density"], point["threshold"]))
        result = _score(point, spec, spec["config"]["seeds"])
        history.append(
            {
                "iteration": iteration,
                "point": copy.deepcopy(point),
                "reason": reason,
                "proposal": proposal,
                **result,
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "bayesian-calibration",
            "engine_version": abmseed.__version__,
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
            "specification": spec,
            "history": history,
            "stop_reason": "exhausted" if len(used) == len(points) else "budget",
        }
    )


def check(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "engine_version",
        "python_implementation",
        "python_version",
        "specification",
        "history",
        "stop_reason",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "bayesian-calibration"
    ):
        raise ValueError("invalid Bayesian calibration record")
    if (
        value["engine_version"] != abmseed.__version__
        or value["python_implementation"] != platform.python_implementation()
        or value["python_version"] != platform.python_version()
    ):
        raise ValueError("engine or Python runtime differs")
    if canonical(run(value["specification"])) != canonical(record):
        raise ValueError("Bayesian calibration replay differs")
    return value


def best(record):
    value = check(record)
    defined = [r for r in value["history"] if r["score"] is not None]
    return min(defined, key=lambda r: r["score"]) if defined else None


def ranking(record):
    value = check(record)
    defined = [r for r in value["history"] if r["score"] is not None]
    return {
        "ranked": sorted(defined, key=lambda r: r["score"]),
        "excluded": len(value["history"]) - len(defined),
    }


def history(record):
    return check(record)["history"]


def undefined(record):
    return [r for r in history(record) if r["score"] is None]


def predict(record, point):
    value = check(record)
    point = _point(point)
    spec = value["specification"]
    if (
        point["density"] not in spec["axes"]["density"]
        or point["threshold"] not in spec["axes"]["threshold"]
    ):
        raise ValueError("point is outside the candidate grid")
    fit = _fit_history(value["history"], spec)
    if fit is None:
        raise ValueError("no defined observations")
    mean, std = _predict(fit, point)
    best_score = min(r["score"] for r in value["history"] if r["score"] is not None)
    return {
        "point": point,
        "mean": mean,
        "std": std,
        "expected_improvement": expected_improvement(
            mean, std, best_score, spec["exploration"]
        ),
        "evaluated": any(r["point"] == point for r in value["history"]),
    }


def extend(record, budget):
    value = check(record)
    spec = copy.deepcopy(value["specification"])
    if type(budget) is not int or budget <= spec["budget"]:
        raise ValueError("new budget must increase")
    spec["budget"] = budget
    extended = run(spec)
    if extended["payload"]["history"][: len(value["history"])] != value["history"]:
        raise ValueError("replayed history differs")
    return wrap(
        {
            "format_version": 1,
            "kind": "bayesian-calibration-extension",
            "source": record,
            "result": extended,
        }
    )


def check_extension(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "source", "result"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "bayesian-calibration-extension"
    ):
        raise ValueError("invalid extension")
    result = verify(value["result"])
    if canonical(
        extend(value["source"], result["specification"]["budget"])
    ) != canonical(record):
        raise ValueError("extension replay differs")
    return value


def holdout(record, seeds):
    value = check(record)
    spec = value["specification"]
    config = copy.deepcopy(spec["config"])
    config["seeds"] = seeds
    normalized = common._config({**config, "metric": "same_neighbor_share"})
    new_seeds = normalized["seeds"]
    if set(new_seeds) & set(spec["config"]["seeds"]):
        raise ValueError("holdout seeds must be disjoint")
    defined = [r for r in value["history"] if r["score"] is not None]
    if not defined:
        raise ValueError("no defined candidate to evaluate")
    point = min(defined, key=lambda r: r["score"])["point"]
    result = _score(point, spec, new_seeds)
    return wrap(
        {
            "format_version": 1,
            "kind": "bayesian-calibration-holdout",
            "source": record,
            "seeds": new_seeds,
            "point": point,
            **result,
        }
    )


def check_holdout(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "source",
        "seeds",
        "point",
        "values",
        "mean",
        "score",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "bayesian-calibration-holdout"
    ):
        raise ValueError("invalid holdout")
    if canonical(holdout(value["source"], value["seeds"])) != canonical(record):
        raise ValueError("holdout replay differs")
    return value


def write_history(record, output):
    value = check(record)
    fields = (
        "iteration",
        "density",
        "threshold",
        "reason",
        "score",
        "mean",
        "proposal_mean",
        "proposal_std",
        "expected_improvement",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in value["history"]:
        writer.writerow(
            {
                "iteration": row["iteration"],
                **row["point"],
                "reason": row["reason"],
                "score": row["score"],
                "mean": row["mean"],
                "proposal_mean": row["proposal"]["mean"],
                "proposal_std": row["proposal"]["std"],
                "expected_improvement": row["proposal"]["expected_improvement"],
            }
        )


def write_seed_results(record, output):
    value = check(record)
    fields = ("iteration", "density", "threshold", "seed", "share")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in value["history"]:
        for seed, share in zip(
            value["specification"]["config"]["seeds"], row["values"]
        ):
            writer.writerow(
                {
                    "iteration": row["iteration"],
                    **row["point"],
                    "seed": seed,
                    "share": share,
                }
            )


def main():
    commands = (
        "run",
        "check",
        "best",
        "ranking",
        "history",
        "undefined",
        "predict",
        "extend",
        "check-extension",
        "holdout",
        "check-holdout",
        "history-csv",
        "seeds-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.bayesian_calibration COMMAND"
        )
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "run":
        result = run(data)
    elif command == "check":
        result = check(data)
    elif command == "best":
        result = best(data)
    elif command == "ranking":
        result = ranking(data)
    elif command == "history":
        result = history(data)
    elif command == "undefined":
        result = undefined(data)
    elif command == "predict":
        result = predict(data["record"], data["point"])
    elif command == "extend":
        result = extend(data["record"], data["budget"])
    elif command == "check-extension":
        result = check_extension(data)
    elif command == "holdout":
        result = holdout(data["record"], data["seeds"])
    elif command == "check-holdout":
        result = check_holdout(data)
    elif command == "history-csv":
        write_history(data, sys.stdout)
        return
    else:
        write_seed_results(data, sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
