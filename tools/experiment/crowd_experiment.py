"""Replayable, sampled-every-step experiments for the native Crowd model.

The model has no checkpoint API: every verification and query reruns it from
its initial scenario. Positions and exit times are retained at every tick.
"""

import copy
import csv
import json
import math
import sys

import abmseed
from .digest import canonical, load_json, verify, wrap


def _number(value):
    if type(value) not in (int, float):
        raise ValueError("coordinates and parameters must be finite numbers")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError("coordinates and parameters must be finite numbers") from None
    if not math.isfinite(number):
        raise ValueError("coordinates and parameters must be finite numbers")
    return number


def _point(value):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("point must contain two numbers")
    return [_number(v) for v in value]


def _spec(spec):
    if not isinstance(spec, dict) or set(spec) != {"config", "people", "steps"}:
        raise ValueError("invalid crowd experiment fields")
    steps = spec["steps"]
    if type(steps) is not int or not 0 <= steps <= 2**32 - 1:
        raise ValueError("steps must fit in u32")
    config = spec["config"]
    if not isinstance(config, dict) or set(config) != {
        "size",
        "radius",
        "speed",
        "dt",
        "obstacles",
    }:
        raise ValueError("invalid crowd configuration fields")
    if not isinstance(config["obstacles"], list):
        raise ValueError("obstacles must be an array")
    obstacles = []
    for obstacle in config["obstacles"]:
        if not isinstance(obstacle, list) or len(obstacle) != 2:
            raise ValueError("obstacle must contain two corners")
        obstacles.append([_point(corner) for corner in obstacle])
    clean_config = {
        "size": _point(config["size"]),
        "radius": _number(config["radius"]),
        "speed": _number(config["speed"]),
        "dt": _number(config["dt"]),
        "obstacles": obstacles,
    }
    if not isinstance(spec["people"], list):
        raise ValueError("people must be an array")
    people = []
    for person in spec["people"]:
        if (
            not isinstance(person, dict)
            or set(person) != {"start", "route"}
            or not isinstance(person["route"], list)
        ):
            raise ValueError("invalid pedestrian fields")
        people.append(
            {
                "start": _point(person["start"]),
                "route": [_point(p) for p in person["route"]],
            }
        )
    return {"config": clean_config, "people": people, "steps": steps}


def run(spec):
    spec = _spec(spec)
    model = abmseed.Crowd.from_data(spec["config"], spec["people"])
    frames = []
    for tick in range(spec["steps"] + 1):
        stats = model.step(0 if tick == 0 else 1)
        states = model.snapshot()
        exited = sum(state["exit_tick"] is not None for state in states)
        if (
            stats["tick"] != tick
            or stats["exited"] != exited
            or stats["active"] + exited != len(states)
        ):
            raise ValueError("native crowd statistics differ from states")
        frames.append(
            {
                "tick": tick,
                "active": stats["active"],
                "exited": exited,
                "blocked_last_step": stats["blocked_last_step"],
                "states": states,
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "crowd-experiment",
            "engine_version": abmseed.__version__,
            "specification": spec,
            "frames": frames,
        }
    )


def check(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value)
        != {"format_version", "kind", "engine_version", "specification", "frames"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "crowd-experiment"
    ):
        raise ValueError("invalid crowd experiment")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["specification"])) != canonical(record):
        raise ValueError("crowd replay differs")
    return value


def frames(record):
    return check(record)["frames"]


def state_at(record, tick):
    value = check(record)
    if type(tick) is not int or not 0 <= tick < len(value["frames"]):
        raise ValueError("tick is outside the run")
    return value["frames"][tick]


def _person(value, person):
    if type(person) is not int or not 0 <= person < len(
        value["specification"]["people"]
    ):
        raise ValueError("invalid pedestrian ID")
    return person


def person_at(record, tick, person):
    value = check(record)
    _person(value, person)
    if type(tick) is not int or not 0 <= tick < len(value["frames"]):
        raise ValueError("tick is outside the run")
    return value["frames"][tick]["states"][person]


def trajectory(record, person):
    value = check(record)
    _person(value, person)
    return [
        {"tick": f["tick"], "person": person, **f["states"][person]}
        for f in value["frames"]
    ]


def active_ids(record, tick):
    return [
        i
        for i, s in enumerate(state_at(record, tick)["states"])
        if s["exit_tick"] is None
    ]


def exited_ids(record, tick):
    return [
        i
        for i, s in enumerate(state_at(record, tick)["states"])
        if s["exit_tick"] is not None
    ]


def exit_times(record):
    value = check(record)
    return [
        {"person": i, "exit_tick": state["exit_tick"]}
        for i, state in enumerate(value["frames"][-1]["states"])
    ]


def first_exit(record):
    exits = [row for row in exit_times(record) if row["exit_tick"] is not None]
    return (
        min(exits, key=lambda row: (row["exit_tick"], row["person"])) if exits else None
    )


def last_exit(record):
    exits = [row for row in exit_times(record) if row["exit_tick"] is not None]
    return (
        max(exits, key=lambda row: (row["exit_tick"], -row["person"]))
        if exits
        else None
    )


def completion_tick(record):
    value = check(record)
    return next((f["tick"] for f in value["frames"] if f["active"] == 0), None)


def counts(record):
    return [
        {k: f[k] for k in ("tick", "active", "exited", "blocked_last_step")}
        for f in frames(record)
    ]


def exit_incidence(record):
    rows = counts(record)
    return [
        {
            "tick": r["tick"],
            "new_exits": r["exited"] - (rows[i - 1]["exited"] if i else 0),
        }
        for i, r in enumerate(rows)
    ]


def blocked_series(record):
    return [
        {"tick": f["tick"], "blocked": f["blocked_last_step"]} for f in frames(record)
    ]


def peak_blocked(record):
    rows = blocked_series(record)
    peak = max(row["blocked"] for row in rows)
    return {
        "blocked": peak,
        "first_tick": next(row["tick"] for row in rows if row["blocked"] == peak),
    }


def progress(record, tick):
    value = check(record)
    if type(tick) is not int or not 0 <= tick < len(value["frames"]):
        raise ValueError("tick is outside the run")
    return [
        {
            "person": i,
            "next_waypoint": s["next_waypoint"],
            "route_length": len(value["specification"]["people"][i]["route"]),
            "exit_tick": s["exit_tick"],
        }
        for i, s in enumerate(value["frames"][tick]["states"])
    ]


def distance_to_exit(record, tick):
    value = check(record)
    if type(tick) is not int or not 0 <= tick < len(value["frames"]):
        raise ValueError("tick is outside the run")
    result = []
    for i, state in enumerate(value["frames"][tick]["states"]):
        end = value["specification"]["people"][i]["route"][-1]
        pos = state["position"]
        result.append(
            {
                "person": i,
                "distance": math.hypot(end[0] - pos[0], end[1] - pos[1]),
                "exited": state["exit_tick"] is not None,
            }
        )
    return result


def path_lengths(record):
    value = check(record)
    fs = value["frames"]
    result = []
    for person in range(len(value["specification"]["people"])):
        segments = []
        for a, b in zip(fs, fs[1:]):
            x = a["states"][person]["position"]
            y = b["states"][person]["position"]
            segments.append(math.hypot(y[0] - x[0], y[1] - x[1]))
        result.append(
            {
                "person": person,
                "distance": math.fsum(segments),
                "exit_tick": fs[-1]["states"][person]["exit_tick"],
            }
        )
    return result


def minimum_clearance(record, tick):
    value = check(record)
    if type(tick) is not int or not 0 <= tick < len(value["frames"]):
        raise ValueError("tick is outside the run")
    states = value["frames"][tick]["states"]
    radius = value["specification"]["config"]["radius"]
    distances = []
    for i, a in enumerate(states):
        if a["exit_tick"] is not None:
            continue
        for j in range(i + 1, len(states)):
            b = states[j]
            if b["exit_tick"] is not None:
                continue
            distances.append(
                (
                    math.hypot(
                        a["position"][0] - b["position"][0],
                        a["position"][1] - b["position"][1],
                    )
                    - 2 * radius,
                    i,
                    j,
                )
            )
    if not distances:
        return None
    clearance, a, b = min(distances)
    return {"a": a, "b": b, "clearance": clearance}


def density_series(record):
    value = check(record)
    w, h = value["specification"]["config"]["size"]
    area = w * h
    return [
        {"tick": f["tick"], "active_per_room_area": f["active"] / area}
        for f in value["frames"]
    ]


def completion_series(record):
    value = check(record)
    n = len(value["specification"]["people"])
    return [
        {"tick": f["tick"], "exited_fraction": f["exited"] / n if n else None}
        for f in value["frames"]
    ]


def summary(record):
    value = check(record)
    fs = value["frames"]
    final = fs[-1]
    population = len(value["specification"]["people"])
    peak = max(f["blocked_last_step"] for f in fs)
    return {
        "digest": record["digest"],
        "steps": value["specification"]["steps"],
        "population": population,
        "active": final["active"],
        "exited": final["exited"],
        "completion_tick": next((f["tick"] for f in fs if f["active"] == 0), None),
        "peak_blocked": peak,
        "first_peak_tick": next(
            f["tick"] for f in fs if f["blocked_last_step"] == peak
        ),
    }


def compare(left, right):
    a, b = check(left), check(right)
    x, y = a["specification"], b["specification"]
    if (
        x["steps"] != y["steps"]
        or any(x["config"][k] != y["config"][k] for k in ("size", "radius", "dt"))
        or [p["start"] for p in x["people"]] != [p["start"] for p in y["people"]]
    ):
        raise ValueError(
            "scenarios require matching steps, size, radius, dt and ordered initial positions"
        )
    rows = []
    for u, v in zip(a["frames"], b["frames"]):
        distances = [
            math.hypot(
                p["position"][0] - q["position"][0], p["position"][1] - q["position"][1]
            )
            for p, q in zip(u["states"], v["states"])
        ]
        rows.append(
            {
                "tick": u["tick"],
                "active_delta": v["active"] - u["active"],
                "exited_delta": v["exited"] - u["exited"],
                "blocked_delta": v["blocked_last_step"] - u["blocked_last_step"],
                "mean_position_difference": (
                    math.fsum(distances) / len(distances) if distances else None
                ),
            }
        )
    return {
        "baseline_digest": left["digest"],
        "treatment_digest": right["digest"],
        "frames": rows,
    }


def write_counts(record, output):
    rows = counts(record)
    fields = ("tick", "active", "exited", "blocked_last_step")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_positions(record, output):
    value = check(record)
    fields = ("tick", "person", "x", "y", "next_waypoint", "exit_tick")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for f in value["frames"]:
        for i, state in enumerate(f["states"]):
            writer.writerow(
                {
                    "tick": f["tick"],
                    "person": i,
                    "x": state["position"][0],
                    "y": state["position"][1],
                    "next_waypoint": state["next_waypoint"],
                    "exit_tick": state["exit_tick"],
                }
            )


def write_exits(record, output):
    rows = exit_times(record)
    writer = csv.DictWriter(
        output, fieldnames=("person", "exit_tick"), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(rows)


def main():
    single = {
        "run": run,
        "check": check,
        "frames": frames,
        "exit-times": exit_times,
        "first-exit": first_exit,
        "last-exit": last_exit,
        "completion-tick": completion_tick,
        "counts": counts,
        "incidence": exit_incidence,
        "blocked": blocked_series,
        "peak-blocked": peak_blocked,
        "path-lengths": path_lengths,
        "density": density_series,
        "completion": completion_series,
        "summary": summary,
    }
    tick_cmd = {
        "state": state_at,
        "active": active_ids,
        "exited": exited_ids,
        "progress": progress,
        "distance-to-exit": distance_to_exit,
        "clearance": minimum_clearance,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(single) | set(tick_cmd) | {
        "person",
        "trajectory",
        "compare",
        "counts-csv",
        "positions-csv",
        "exits-csv",
    }:
        raise SystemExit("usage: python -m tools.experiment.crowd_experiment COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command in tick_cmd:
        result = tick_cmd[command](data["record"], data["tick"])
    elif command == "person":
        result = person_at(data["record"], data["tick"], data["person"])
    elif command == "trajectory":
        result = trajectory(data["record"], data["person"])
    elif command == "compare":
        result = compare(data["baseline"], data["treatment"])
    elif command == "counts-csv":
        write_counts(data, sys.stdout)
        return
    elif command == "positions-csv":
        write_positions(data, sys.stdout)
        return
    elif command == "exits-csv":
        write_exits(data, sys.stdout)
        return
    else:
        result = single[command](data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
