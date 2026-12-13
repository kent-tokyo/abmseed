"""Chronological validation for observed Schelling time series.

Each fold selects a candidate using earlier observations only, then evaluates
that candidate on a later, nonoverlapping observation window and disjoint
simulation seeds. Temporal separation does not imply independent observations.
"""

import copy
import csv
import json
import sys

import abmseed
from . import observed_calibration as calibration
from .digest import canonical, load_json, verify, wrap


def _request(request):
    if not isinstance(request, dict) or set(request) != {
        "specification",
        "windows",
        "validation_seeds",
    }:
        raise ValueError("invalid validation request fields")
    spec = calibration._spec(request["specification"])
    seeds = request["validation_seeds"]
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("validation seeds must be nonempty")
    seeds = [calibration._u64(seed) for seed in seeds]
    if len(set(seeds)) != len(seeds) or set(seeds) & set(spec["seeds"]):
        raise ValueError(
            "validation seeds must be distinct and disjoint from training seeds"
        )
    windows = request["windows"]
    if not isinstance(windows, list) or not windows:
        raise ValueError("windows must be nonempty")
    clean = []
    previous_end = 0
    for window in windows:
        if not isinstance(window, dict) or set(window) != {"start", "end"}:
            raise ValueError("invalid validation window fields")
        start, end = window["start"], window["end"]
        if (
            type(start) is not int
            or type(end) is not int
            or not 1 <= start < end <= 2**32
            or start < previous_end
        ):
            raise ValueError(
                "validation windows must be ordered, nonoverlapping and within tick range"
            )
        previous_end = end
        clean.append({"start": start, "end": end})
    return {"specification": spec, "windows": clean, "validation_seeds": seeds}


def plan(request):
    req = _request(request)
    observations = req["specification"]["observations"]
    result = []
    for i, window in enumerate(req["windows"]):
        training = [
            j for j, row in enumerate(observations) if row["tick"] < window["start"]
        ]
        validation = [
            j
            for j, row in enumerate(observations)
            if window["start"] <= row["tick"] < window["end"]
        ]
        if not training or not validation:
            raise ValueError(
                "each window requires earlier training and validation observations"
            )
        included = set(training) | set(validation)
        result.append(
            {
                "fold": i,
                **window,
                "training_indices": training,
                "validation_indices": validation,
                "excluded_indices": [
                    j for j in range(len(observations)) if j not in included
                ],
            }
        )
    return result


def run(request):
    req = _request(request)
    splits = plan(req)
    source = req["specification"]
    folds = []
    for split in splits:
        training_spec = copy.deepcopy(source)
        training_spec["observations"] = [
            source["observations"][i] for i in split["training_indices"]
        ]
        training = calibration.evaluate(training_spec)
        ranking = calibration.rank(training)
        if not ranking["ranked"]:
            raise ValueError(f"fold {split['fold']} has no valid training candidate")
        chosen = ranking["ranked"][0]["candidate"]
        validation_spec = copy.deepcopy(source)
        validation_spec["seeds"] = req["validation_seeds"]
        validation_spec["candidates"] = [chosen]
        validation_spec["observations"] = [
            source["observations"][i] for i in split["validation_indices"]
        ]
        validation = calibration.evaluate(validation_spec)
        folds.append(
            {
                **split,
                "training": training,
                "ranking": ranking,
                "selected": chosen,
                "validation": validation,
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "rolling-observed-validation",
            "engine_version": abmseed.__version__,
            "request": req,
            "folds": folds,
        }
    )


def check(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value)
        != {"format_version", "kind", "engine_version", "request", "folds"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "rolling-observed-validation"
    ):
        raise ValueError("invalid validation record")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["request"])) != canonical(record):
        raise ValueError("validation replay differs")
    return value


def folds(record):
    return check(record)["folds"]


def fold(record, index):
    value = check(record)
    if type(index) is not int or not 0 <= index < len(value["folds"]):
        raise ValueError("invalid fold index")
    return value["folds"][index]


def selections(record):
    return [
        {
            "fold": row["fold"],
            "start": row["start"],
            "end": row["end"],
            "candidate": row["selected"],
        }
        for row in folds(record)
    ]


def training_ranking(record, index):
    return fold(record, index)["ranking"]


def validation_rows(record):
    result = []
    for item in folds(record):
        rows = item["validation"]["payload"]["results"][0]["rows"]
        for source_index, row in zip(item["validation_indices"], rows):
            result.append(
                {
                    "fold": item["fold"],
                    "source_index": source_index,
                    "candidate_id": item["selected"]["id"],
                    **row,
                }
            )
    return result


def training_rows(record, index):
    item = fold(record, index)
    chosen = item["selected"]["id"]
    result = next(
        r
        for r in item["training"]["payload"]["results"]
        if r["candidate"]["id"] == chosen
    )
    return [
        {"source_index": source_index, **row}
        for source_index, row in zip(item["training_indices"], result["rows"])
    ]


def fold_scores(record):
    result = []
    for item in folds(record):
        train = item["ranking"]["ranked"][0]["score"]
        validation = item["validation"]["payload"]["results"][0]
        result.append(
            {
                "fold": item["fold"],
                "start": item["start"],
                "end": item["end"],
                "candidate": item["selected"],
                "training_observations": len(item["training_indices"]),
                "validation_observations": len(item["validation_indices"]),
                "training_score": train,
                "validation_score": validation["score"],
            }
        )
    return result


def overall_score(record):
    rows = validation_rows(record)
    return {
        "observations": len(rows),
        "defined": sum(r["residual"] is not None for r in rows),
        "score": calibration._metrics(rows),
    }


def metric_scores(record):
    rows = validation_rows(record)
    result = []
    for metric in sorted({r["metric"] for r in rows}):
        group = [r for r in rows if r["metric"] == metric]
        result.append(
            {
                "metric": metric,
                "observations": len(group),
                "defined": sum(r["residual"] is not None for r in group),
                "score": calibration._metrics(group),
            }
        )
    return result


def missing(record):
    return [row for row in validation_rows(record) if row["residual"] is None]


def largest_residuals(record, limit):
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")
    rows = [row for row in validation_rows(record) if row["residual"] is not None]
    return sorted(rows, key=lambda row: -abs(row["residual"]))[:limit]


def validation_at(record, tick):
    if type(tick) is not int or not 0 <= tick <= 2**32 - 1:
        raise ValueError("tick must fit in u32")
    return [row for row in validation_rows(record) if row["tick"] == tick]


def metric_rows(record, metric):
    if type(metric) is not str or metric not in calibration._METRICS:
        raise ValueError("invalid metric")
    return [row for row in validation_rows(record) if row["metric"] == metric]


def source(record):
    return check(record)["request"]


def write_residuals(record, output):
    rows = validation_rows(record)
    fields = (
        "fold",
        "source_index",
        "candidate_id",
        "tick",
        "metric",
        "value",
        "weight",
        "mean",
        "residual",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row[k] for k in fields})


def write_folds(record, output):
    rows = fold_scores(record)
    fields = (
        "fold",
        "start",
        "end",
        "candidate_id",
        "training_observations",
        "validation_observations",
        "training_mae",
        "validation_mae",
        "validation_rmse",
        "validation_bias",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        validation = row["validation_score"] or {}
        writer.writerow(
            {
                "fold": row["fold"],
                "start": row["start"],
                "end": row["end"],
                "candidate_id": row["candidate"]["id"],
                "training_observations": row["training_observations"],
                "validation_observations": row["validation_observations"],
                "training_mae": row["training_score"]["weighted_mae"],
                "validation_mae": validation.get("weighted_mae"),
                "validation_rmse": validation.get("weighted_rmse"),
                "validation_bias": validation.get("weighted_bias"),
            }
        )


def write_predictions(record, output):
    value = check(record)
    seeds = value["request"]["validation_seeds"]
    rows = []
    for item in value["folds"]:
        for source_index, row in zip(
            item["validation_indices"],
            item["validation"]["payload"]["results"][0]["rows"],
        ):
            for seed, prediction in zip(seeds, row["predictions"]):
                rows.append(
                    {
                        "fold": item["fold"],
                        "source_index": source_index,
                        "candidate_id": item["selected"]["id"],
                        "tick": row["tick"],
                        "metric": row["metric"],
                        "seed": seed,
                        "prediction": prediction,
                    }
                )
    fields = (
        "fold",
        "source_index",
        "candidate_id",
        "tick",
        "metric",
        "seed",
        "prediction",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    singles = {
        "plan": plan,
        "run": run,
        "check": check,
        "folds": folds,
        "selections": selections,
        "validation-rows": validation_rows,
        "fold-scores": fold_scores,
        "overall": overall_score,
        "metric-scores": metric_scores,
        "missing": missing,
        "source": source,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(singles) | {
        "fold",
        "training-ranking",
        "training-rows",
        "largest",
        "at-tick",
        "metric",
        "residuals-csv",
        "folds-csv",
        "predictions-csv",
    }:
        raise SystemExit("usage: python -m tools.experiment.rolling_validation COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "fold":
        result = fold(data["record"], data["fold"])
    elif command == "training-ranking":
        result = training_ranking(data["record"], data["fold"])
    elif command == "training-rows":
        result = training_rows(data["record"], data["fold"])
    elif command == "largest":
        result = largest_residuals(data["record"], data["limit"])
    elif command == "at-tick":
        result = validation_at(data["record"], data["tick"])
    elif command == "metric":
        result = metric_rows(data["record"], data["metric"])
    elif command == "residuals-csv":
        write_residuals(data, sys.stdout)
        return
    elif command == "folds-csv":
        write_folds(data, sys.stdout)
        return
    elif command == "predictions-csv":
        write_predictions(data, sys.stdout)
        return
    else:
        result = singles[command](data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
