"""Run paired Schelling checkpoints over explicit simulation seeds.

The JSON-compatible batch retains stable input order and all checkpoints.
Its digest detects changes but does not authenticate the source or the binary.
"""

import copy
import csv
import json
import math
import sys
from .checkpoint_steps import check_tick_advance
from . import (
    checkpoint_compare,
    checkpoint_divergence,
    checkpoint_fork,
    holdout_interval,
    schelling_checkpoint,
)
from .digest import load_json, verify, wrap


KIND = "schelling-checkpoint-batch"


def _u64(seed):
    if isinstance(seed, bool) or not isinstance(seed, (int, str)):
        raise ValueError("seed must be an integer or decimal text")
    if isinstance(seed, str) and (not seed.isascii() or not seed.isdecimal()):
        raise ValueError("seed must be decimal text")
    value = int(seed)
    if not 0 <= value < 2**64:
        raise ValueError("seed outside u64 range")
    return value


def _steps(steps):
    if (
        isinstance(steps, bool)
        or not isinstance(steps, int)
        or not 0 <= steps <= 2**32 - 1
    ):
        raise ValueError("steps must fit in u32")
    return steps


def _make(states, initial_density):
    first = states[0]["payload"]["checkpoint"]
    payload = {
        "format_version": 1,
        "kind": KIND,
        "engine_version": first["engine_version"],
        "width": first["width"],
        "height": first["height"],
        "initial_density": initial_density,
        "threshold": first["threshold"],
        "tick": first["tick"],
        "entries": [
            {"index": i, "seed": s["payload"]["checkpoint"]["seed"], "checkpoint": s}
            for i, s in enumerate(states)
        ],
    }
    return wrap(payload)


def create(width, height, density, threshold, seeds):
    for name, value in (("width", width), ("height", height)):
        if type(value) is not int or not 0 <= value <= 2**32 - 1:
            raise ValueError(f"{name} must fit in u32")
    for name, value in (("density", density), ("threshold", threshold)):
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError(f"{name} must be an integer between 0 and 100")
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be a nonempty list")
    values = [_u64(seed) for seed in seeds]
    states = [
        schelling_checkpoint.create(width, height, density, threshold, seed)
        for seed in values
    ]
    return _make(states, density)


def inspect(batch):
    payload = verify(batch)
    fields = {
        "format_version",
        "kind",
        "engine_version",
        "width",
        "height",
        "initial_density",
        "threshold",
        "tick",
        "entries",
    }
    if (
        not isinstance(payload, dict)
        or set(payload) != fields
        or type(payload["format_version"]) is not int
        or payload["format_version"] != 1
        or payload["kind"] != KIND
    ):
        raise ValueError("invalid batch format")
    if (
        type(payload["initial_density"]) is not int
        or not 0 <= payload["initial_density"] <= 100
    ):
        raise ValueError("invalid initial density")
    entries = payload["entries"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("batch must contain checkpoints")
    for index, row in enumerate(entries):
        if (
            not isinstance(row, dict)
            or set(row) != {"index", "seed", "checkpoint"}
            or type(row["index"]) is not int
            or row["index"] != index
        ):
            raise ValueError(f"entry {index} has invalid index or fields")
        state = row["checkpoint"]
        schelling_checkpoint.restore(state)
        cp = state["payload"]["checkpoint"]
        if type(row["seed"]) is not str or row["seed"] != cp["seed"]:
            raise ValueError(f"entry {index} seed differs")
        for key in ("engine_version", "width", "height", "threshold", "tick"):
            if type(payload[key]) is not type(cp[key]) or payload[key] != cp[key]:
                raise ValueError(f"entry {index} differs in {key}")
    return copy.deepcopy(payload)


def advance(batch, steps):
    _steps(steps)
    payload = inspect(batch)
    check_tick_advance(int(payload["tick"]), steps)
    return _make(
        [
            schelling_checkpoint.advance(row["checkpoint"], steps)["checkpoint"]
            for row in payload["entries"]
        ],
        payload["initial_density"],
    )


def fork(batch, threshold):
    payload = inspect(batch)
    # Validate the threshold once, before creating a partial result.
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, int)
        or not 0 <= threshold <= 100
    ):
        raise ValueError("invalid threshold")
    return _make(
        [
            checkpoint_fork.fork(row["checkpoint"], threshold)
            for row in payload["entries"]
        ],
        payload["initial_density"],
    )


def select(batch, indices):
    """Select replicas by index and retain their source mapping."""
    payload = inspect(batch)
    if not isinstance(indices, list) or not indices:
        raise ValueError("indices must be a nonempty list")
    if any(type(i) is not int or not 0 <= i < len(payload["entries"]) for i in indices):
        raise ValueError("invalid replica index")
    if len(set(indices)) != len(indices):
        raise ValueError("replica indices must be unique")
    selected = _make(
        [payload["entries"][i]["checkpoint"] for i in indices],
        payload["initial_density"],
    )
    return {
        "format_version": 1,
        "source_digest": batch["digest"],
        "source_indices": list(indices),
        "batch": selected,
    }


def extract(batch, index):
    """Extract a checked replica while retaining its batch and index."""
    payload = inspect(batch)
    if type(index) is not int or not 0 <= index < len(payload["entries"]):
        raise ValueError("invalid replica index")
    row = payload["entries"][index]
    return {
        "format_version": 1,
        "source_digest": batch["digest"],
        "index": index,
        "seed": row["seed"],
        "checkpoint": row["checkpoint"],
    }


def split(batch, size):
    """Split a batch into ordered nonempty parts with source index maps."""
    if type(size) is not int or size < 1:
        raise ValueError("size must be a positive integer")
    payload = inspect(batch)
    parts = []
    for start in range(0, len(payload["entries"]), size):
        indices = list(range(start, min(start + size, len(payload["entries"]))))
        states = [payload["entries"][i]["checkpoint"] for i in indices]
        parts.append(
            {
                "format_version": 1,
                "source_digest": batch["digest"],
                "source_indices": indices,
                "batch": _make(states, payload["initial_density"]),
            }
        )
    return {"format_version": 1, "source_digest": batch["digest"], "parts": parts}


def combine(batches):
    """Concatenate compatible batches in input order with a source map."""
    if not isinstance(batches, list) or not batches:
        raise ValueError("batches must be a nonempty list")
    payloads = [inspect(batch) for batch in batches]
    first = payloads[0]
    for payload in payloads[1:]:
        for key in (
            "engine_version",
            "width",
            "height",
            "initial_density",
            "threshold",
            "tick",
        ):
            if first[key] != payload[key]:
                raise ValueError(f"batches differ in {key}")
    states = [
        entry["checkpoint"] for payload in payloads for entry in payload["entries"]
    ]
    return {
        "format_version": 1,
        "sources": [
            {"digest": batch["digest"], "count": len(payload["entries"])}
            for batch, payload in zip(batches, payloads)
        ],
        "batch": _make(states, first["initial_density"]),
    }


def compare(baseline, treatment):
    a, b = inspect(baseline), inspect(treatment)
    for key in ("engine_version", "width", "height", "initial_density", "tick"):
        if a[key] != b[key]:
            raise ValueError(f"batches differ in {key}")
    if [e["seed"] for e in a["entries"]] != [e["seed"] for e in b["entries"]]:
        raise ValueError("batch seeds or order differ")
    rows = []
    for left, right in zip(a["entries"], b["entries"]):
        result = checkpoint_compare.compare(left["checkpoint"], right["checkpoint"])
        rows.append(
            {"index": left["index"], "seed": left["seed"], "comparison": result}
        )
    return {
        "format_version": 1,
        "baseline_digest": baseline["digest"],
        "treatment_digest": treatment["digest"],
        "tick": a["tick"],
        "pairs": rows,
    }


def paired_interval(baseline, treatment, seed, confidence, resamples):
    """Bootstrap paired final share differences across distinct matched seeds."""
    checked = compare(baseline, treatment)
    left, right = inspect(baseline), inspect(treatment)
    seeds = [row["seed"] for row in left["entries"]]
    if len(set(seeds)) != len(seeds):
        raise ValueError("paired intervals require distinct seeds")

    def outcomes(payload):
        return [
            {
                "seed": row["seed"],
                "statistics": schelling_checkpoint.restore(row["checkpoint"]).step(0),
            }
            for row in payload["entries"]
        ]

    data = {
        "seeds": seeds,
        "candidates": [
            {"index": 0, "outcomes": outcomes(left)},
            {"index": 1, "outcomes": outcomes(right)},
        ],
    }
    result = holdout_interval.interval(data, 0, 1, seed, confidence, resamples)
    return {
        "format_version": 1,
        "baseline_digest": checked["baseline_digest"],
        "treatment_digest": checked["treatment_digest"],
        "tick": checked["tick"],
        "interval": result,
    }


def verify_trajectory(initial, final, steps):
    """Rerun every replica and require the exact recorded final batch."""
    _steps(steps)
    inspect(final)
    expected = advance(initial, steps)
    if expected["digest"] != final["digest"]:
        raise ValueError("batch trajectory differs")
    return {
        "format_version": 1,
        "initial_digest": initial["digest"],
        "final_digest": final["digest"],
        "steps": steps,
        "replicas": len(inspect(final)["entries"]),
    }


def divergence(baseline, treatment, steps):
    _steps(steps)
    a, b = inspect(baseline), inspect(treatment)
    check = compare(baseline, treatment)
    if any(
        row["comparison"]["agents_moved"] or row["comparison"]["different_cells"]
        for row in check["pairs"]
    ):
        raise ValueError("starting states differ")
    rows = []
    for left, right in zip(a["entries"], b["entries"]):
        result = checkpoint_divergence.find(
            left["checkpoint"], right["checkpoint"], steps
        )
        rows.append(
            {
                "index": left["index"],
                "seed": left["seed"],
                "first_decision": result["first_decision"],
                "first_decision_tick_decimal": result["first_decision_tick_decimal"],
                "first_movement": result["first_movement"],
                "first_movement_tick_decimal": result["first_movement_tick_decimal"],
            }
        )
    return {
        "format_version": 1,
        "baseline_digest": baseline["digest"],
        "treatment_digest": treatment["digest"],
        "start_tick": a["tick"],
        "steps": steps,
        "pairs": rows,
    }


def summarize(batch):
    payload = inspect(batch)
    rows = []
    shares = []
    for entry in payload["entries"]:
        model = schelling_checkpoint.restore(entry["checkpoint"])
        stats = model.step(0)
        share = stats["same_neighbor_share"]
        if share is not None:
            shares.append(share)
        rows.append(
            {"index": entry["index"], "seed": entry["seed"], "statistics": stats}
        )
    return {
        "format_version": 1,
        "digest": batch["digest"],
        "tick": payload["tick"],
        "replicas": len(rows),
        "valid_shares": len(shares),
        "mean_share": math.fsum(shares) / len(shares) if shares else None,
        "replicates": rows,
    }


def write_csv(batch, output):
    summary = summarize(batch)
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "index",
            "seed",
            "tick",
            "moves",
            "unhappy_count",
            "population",
            "same_neighbor_share",
        ]
    )
    for row in summary["replicates"]:
        stats = row["statistics"]
        writer.writerow(
            [
                row["index"],
                row["seed"],
                summary["tick"],
                stats["moves"],
                stats["unhappy_count"],
                stats["population"],
                stats["same_neighbor_share"],
            ]
        )


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (
        "create",
        "inspect",
        "advance",
        "fork",
        "select",
        "extract",
        "split",
        "combine",
        "compare",
        "interval",
        "verify",
        "divergence",
        "summary",
        "csv",
    ):
        raise SystemExit(
            "usage: python -m tools.experiment.checkpoint_batch create|inspect|advance|fork|select|extract|split|combine|compare|interval|verify|divergence|summary|csv"
        )
    data = load_json(sys.stdin)
    command = sys.argv[1]
    if command == "create":
        result = create(
            *(data[k] for k in ("width", "height", "density", "threshold", "seeds"))
        )
    elif command == "inspect":
        result = inspect(data)
    elif command == "advance":
        result = advance(data["batch"], data["steps"])
    elif command == "fork":
        result = fork(data["batch"], data["threshold"])
    elif command == "select":
        result = select(data["batch"], data["indices"])
    elif command == "extract":
        result = extract(data["batch"], data["index"])
    elif command == "split":
        result = split(data["batch"], data["size"])
    elif command == "combine":
        result = combine(data["batches"])
    elif command == "compare":
        result = compare(data["baseline"], data["treatment"])
    elif command == "interval":
        result = paired_interval(
            *(
                data[k]
                for k in ("baseline", "treatment", "seed", "confidence", "resamples")
            )
        )
    elif command == "verify":
        result = verify_trajectory(data["initial"], data["final"], data["steps"])
    elif command == "divergence":
        result = divergence(data["baseline"], data["treatment"], data["steps"])
    elif command == "summary":
        result = summarize(data)
    else:
        write_csv(data, sys.stdout)
        return
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
