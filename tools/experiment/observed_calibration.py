"""Calibrate Schelling parameters to weighted observed time-series targets.

Scores compare observations with means across explicitly supplied simulation
seeds. Held-out simulation seeds do not constitute held-out observations.
"""

import copy
import csv
from decimal import Decimal, localcontext
from fractions import Fraction
import json
import math
import sys

import abmseed
from .digest import canonical, load_json, verify, wrap

_METRICS = {"same_neighbor_share", "unhappy_count", "population", "moves"}


def _number(value, name):
    if type(value) not in (int, float):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be a finite number") from None
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def _u64(value):
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError("seed must be canonical decimal text")
    else:
        raise ValueError("seed must be a u64 integer or canonical decimal text")
    if not 0 <= number < 2**64:
        raise ValueError("seed must fit in u64")
    return str(number)


def _observations(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("observations must be a nonempty array")
    result = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "tick",
            "metric",
            "value",
            "weight",
        }:
            raise ValueError(
                "observation fields must be tick, metric, value and weight"
            )
        tick, metric = row["tick"], row["metric"]
        if type(tick) is not int or not 0 <= tick <= 2**32 - 1:
            raise ValueError("observation tick must fit in u32")
        if type(metric) is not str or metric not in _METRICS:
            raise ValueError("unknown observation metric")
        value, weight = _number(row["value"], "value"), _number(row["weight"], "weight")
        if value < 0 or (metric == "same_neighbor_share" and value > 1):
            raise ValueError("observation outside metric range")
        if weight <= 0:
            raise ValueError("weight must be positive")
        result.append(
            {"tick": tick, "metric": metric, "value": value, "weight": weight}
        )
    return result


def read_observations(source):
    reader = csv.DictReader(source)
    if reader.fieldnames != ["tick", "metric", "value", "weight"]:
        raise ValueError("CSV header must be tick,metric,value,weight")
    rows = []
    for row in reader:
        if None in row or any(row.get(k) is None for k in reader.fieldnames):
            raise ValueError("CSV row must have exactly four fields")
        tick = row["tick"]
        if not tick.isascii() or not tick.isdecimal() or str(int(tick)) != tick:
            raise ValueError("CSV tick must be canonical decimal text")
        try:
            value, weight = float(row["value"]), float(row["weight"])
        except ValueError:
            raise ValueError("CSV value and weight must be numbers") from None
        rows.append(
            {
                "tick": int(tick),
                "metric": row["metric"],
                "value": value,
                "weight": weight,
            }
        )
    return _observations(rows)


def _spec(spec):
    if not isinstance(spec, dict) or set(spec) != {
        "width",
        "height",
        "seeds",
        "candidates",
        "observations",
    }:
        raise ValueError("invalid calibration specification fields")
    width, height = spec["width"], spec["height"]
    if (
        type(width) is not int
        or type(height) is not int
        or width < 3
        or height < 3
        or width * height > 4_194_304
    ):
        raise ValueError("invalid grid dimensions")
    seeds = spec["seeds"]
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be a nonempty array")
    seeds = [_u64(seed) for seed in seeds]
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be distinct")
    candidates = spec["candidates"]
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("candidates must be a nonempty array")
    ids = set()
    clean = []
    for row in candidates:
        if not isinstance(row, dict) or set(row) != {"id", "density", "threshold"}:
            raise ValueError("invalid candidate fields")
        ident, density, threshold = row["id"], row["density"], row["threshold"]
        if type(ident) is not int or ident < 0 or ident in ids:
            raise ValueError("candidate IDs must be distinct nonnegative integers")
        if any(type(v) is not int or not 0 <= v <= 100 for v in (density, threshold)):
            raise ValueError("candidate percentages must be integers from 0 to 100")
        ids.add(ident)
        clean.append({"id": ident, "density": density, "threshold": threshold})
    return {
        "width": width,
        "height": height,
        "seeds": seeds,
        "candidates": clean,
        "observations": _observations(spec["observations"]),
    }


def _metrics(rows):
    if any(row["residual"] is None for row in rows):
        return None
    max_weight = max(row["weight"] for row in rows)
    scaled = [row["weight"] / max_weight for row in rows]
    total = math.fsum(scaled)
    weights = [weight / total for weight in scaled]
    errors = [row["residual"] for row in rows]
    # Split powers of two before applying a subnormal weight: calculating
    # the normalized ratio first can discard a representable contribution.
    def small_terms(weight, error):
        wm, we = math.frexp(weight)
        mm, me = math.frexp(max_weight)
        em, ee = math.frexp(error)
        exponent = we - me
        linear = math.ldexp((em * wm / mm) / total, ee + exponent)
        if exponent % 2:
            wm *= 2
            exponent -= 1
        root = math.ldexp(em * math.sqrt((wm / mm) / total), ee + exponent // 2)
        return linear, root

    terms, root_terms = [], []
    for row, weight in zip(rows, weights):
        error = row["residual"]
        if weight < sys.float_info.min:
            term, root_term = small_terms(row["weight"], error)
        else:
            term, root_term = weight * error, math.sqrt(weight) * error
        terms.append(term)
        root_terms.append(root_term)
    magnitude = math.fsum(abs(term) for term in terms)
    bias = math.fsum(terms)
    # Products near the subnormal limit can round away individually even when
    # their aggregate is representable. Severe cancellation also magnifies
    # individual product rounding errors. Use higher precision only then.
    fragile = any(error != 0 and (abs(term) < sys.float_info.min or abs(root) < sys.float_info.min)
                  for error, term, root in zip(errors, terms, root_terms))
    if fragile or (magnitude and abs(bias) < magnitude * 1e-12):
        weights_exact = [Fraction(row["weight"]) for row in rows]
        errors_exact = [Fraction(error) for error in errors]
        total_exact = sum(weights_exact, Fraction(0))
        exact_bias = sum((w * e for w, e in zip(weights_exact, errors_exact)), Fraction(0)) / total_exact
        if not fragile:
            return {"weighted_mae": magnitude, "weighted_rmse": math.hypot(*root_terms),
                    "weighted_bias": float(exact_bias)}
        exact_mae = sum((w * abs(e) for w, e in zip(weights_exact, errors_exact)), Fraction(0)) / total_exact
        with localcontext() as context:
            context.prec = 80
            weights_decimal = [Decimal.from_float(float(row["weight"])) for row in rows]
            errors_decimal = [Decimal.from_float(float(error)) for error in errors]
            square = sum((w * e * e for w, e in zip(weights_decimal, errors_decimal)), Decimal(0))
            exact_rmse = (square / sum(weights_decimal, Decimal(0))).sqrt()
        return {"weighted_mae": float(exact_mae), "weighted_rmse": float(exact_rmse),
                "weighted_bias": float(exact_bias)}
    return {"weighted_mae": magnitude, "weighted_rmse": math.hypot(*root_terms), "weighted_bias": bias}



def evaluate(spec):
    spec = _spec(spec)
    ticks = sorted({o["tick"] for o in spec["observations"]})
    results = []
    for candidate in spec["candidates"]:
        predictions = []
        for seed in spec["seeds"]:
            model = abmseed.Schelling(
                spec["width"],
                spec["height"],
                candidate["density"],
                candidate["threshold"],
                int(seed),
            )
            previous = 0
            sampled = {}
            for tick in ticks:
                sampled[tick] = model.step(tick - previous)
                previous = tick
            predictions.append(sampled)
        rows = []
        for index, observation in enumerate(spec["observations"]):
            values = [
                sampled[observation["tick"]][observation["metric"]]
                for sampled in predictions
            ]
            mean = (
                math.fsum(values) / len(values)
                if all(v is not None for v in values)
                else None
            )
            rows.append(
                {
                    "observation_index": index,
                    **observation,
                    "predictions": values,
                    "mean": mean,
                    "residual": (
                        mean - observation["value"] if mean is not None else None
                    ),
                }
            )
        results.append(
            {
                "candidate": copy.deepcopy(candidate),
                "rows": rows,
                "score": _metrics(rows),
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "observed-calibration",
            "engine_version": abmseed.__version__,
            "specification": spec,
            "results": results,
        }
    )


def check(record):
    payload = verify(record)
    if (
        not isinstance(payload, dict)
        or set(payload)
        != {"format_version", "kind", "engine_version", "specification", "results"}
        or type(payload["format_version"]) is not int
        or payload["format_version"] != 1
        or payload["kind"] != "observed-calibration"
    ):
        raise ValueError("invalid calibration record")
    if payload["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(evaluate(payload["specification"])) != canonical(record):
        raise ValueError("calibration replay differs")
    return payload


def rank(record):
    payload = check(record)
    scored = [r for r in payload["results"] if r["score"] is not None]
    scored.sort(key=lambda r: r["score"]["weighted_mae"])
    return {
        "source_digest": record["digest"],
        "ranked": [{"candidate": r["candidate"], "score": r["score"]} for r in scored],
        "excluded": len(payload["results"]) - len(scored),
    }


def holdout(record, seeds):
    training = check(record)
    spec = copy.deepcopy(training["specification"])
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("holdout seeds must be a nonempty array")
    parsed = [_u64(seed) for seed in seeds]
    if len(set(parsed)) != len(parsed) or set(parsed) & set(spec["seeds"]):
        raise ValueError("holdout seeds must be distinct and absent from training")
    spec["seeds"] = parsed
    return wrap(
        {
            "format_version": 1,
            "kind": "observed-calibration-holdout",
            "training": record,
            "evaluation": evaluate(spec),
        }
    )


def check_holdout(record):
    payload = verify(record)
    if (
        not isinstance(payload, dict)
        or set(payload) != {"format_version", "kind", "training", "evaluation"}
        or type(payload["format_version"]) is not int
        or payload["format_version"] != 1
        or payload["kind"] != "observed-calibration-holdout"
    ):
        raise ValueError("invalid calibration holdout")
    evaluation = verify(payload["evaluation"])
    if canonical(
        holdout(payload["training"], evaluation["specification"]["seeds"])
    ) != canonical(record):
        raise ValueError("holdout replay differs")
    return payload


def write_residuals(record, output):
    payload = check(record)
    fields = (
        "candidate_id",
        "observation_index",
        "tick",
        "metric",
        "observed",
        "weight",
        "mean",
        "residual",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for result in payload["results"]:
        for row in result["rows"]:
            writer.writerow(
                {
                    "candidate_id": result["candidate"]["id"],
                    "observation_index": row["observation_index"],
                    "tick": row["tick"],
                    "metric": row["metric"],
                    "observed": row["value"],
                    "weight": row["weight"],
                    "mean": row["mean"],
                    "residual": row["residual"],
                }
            )


def write_scores(record, output):
    payload = check(record)
    fields = (
        "candidate_id",
        "density",
        "threshold",
        "weighted_mae",
        "weighted_rmse",
        "weighted_bias",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for result in payload["results"]:
        candidate, score = result["candidate"], result["score"]
        writer.writerow(
            {
                "candidate_id": candidate["id"],
                "density": candidate["density"],
                "threshold": candidate["threshold"],
                **(score if score is not None else {k: None for k in fields[3:]}),
            }
        )


def main():
    commands = (
        "import-csv",
        "evaluate",
        "check",
        "rank",
        "holdout",
        "check-holdout",
        "residuals-csv",
        "scores-csv",
    )
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.observed_calibration COMMAND"
        )
    command = sys.argv[1]
    if command == "import-csv":
        result = read_observations(sys.stdin)
    else:
        data = load_json(sys.stdin)
        if command == "evaluate":
            result = evaluate(data)
        elif command == "check":
            result = check(data)
        elif command == "rank":
            result = rank(data)
        elif command == "holdout":
            result = holdout(data["training"], data["seeds"])
        elif command == "check-holdout":
            result = check_holdout(data)
        elif command == "residuals-csv":
            write_residuals(data, sys.stdout)
            return
        else:
            write_scores(data, sys.stdout)
            return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
