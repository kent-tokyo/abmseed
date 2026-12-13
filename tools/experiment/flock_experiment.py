"""Replayable Flock experiments and periodic-space analysis.

Boid IDs are stable indices. Minimum-image displacement compares sampled
positions and does not represent the actual path travelled between samples.
"""

import copy
import csv
import json
import math
import sys
from collections import Counter, deque

import abmseed
from .digest import canonical, load_json, verify, wrap

_CONFIG = ("width", "height", "radius", "separation", "speed", "dt")


def _finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _tick(value):
    if type(value) is not str or not value.isascii() or not value.isdecimal():
        raise ValueError("tick must be canonical u64 text")
    number = int(value)
    if not 0 <= number < 2**64 or str(number) != value:
        raise ValueError("tick must be canonical u64 text")
    return number


def capture(model):
    return wrap(
        {
            "format_version": 1,
            "kind": "flock-checkpoint",
            "checkpoint": model.checkpoint(),
        }
    )


def restore(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "checkpoint"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "flock-checkpoint"
    ):
        raise ValueError("invalid flock checkpoint")
    cp = value["checkpoint"]
    if not isinstance(cp, dict) or set(cp) != {
        "format_version",
        "engine_version",
        "config",
        "boids",
        "tick",
    }:
        raise ValueError("invalid checkpoint fields")
    _tick(cp["tick"])
    if (
        not isinstance(cp["config"], dict)
        or set(cp["config"]) != set(_CONFIG)
        or not all(_finite(v) for v in cp["config"].values())
    ):
        raise ValueError("invalid flock configuration")
    if not isinstance(cp["boids"], list):
        raise ValueError("boids must be an array")
    for boid in cp["boids"]:
        if (
            not isinstance(boid, dict)
            or set(boid) != {"x", "y", "vx", "vy"}
            or not all(_finite(v) for v in boid.values())
        ):
            raise ValueError("invalid boid")
    return abmseed.Flock.from_checkpoint(cp)


def initial(config, boids):
    if (
        not isinstance(config, dict)
        or set(config) != set(_CONFIG)
        or not all(_finite(config[k]) for k in _CONFIG)
    ):
        raise ValueError("invalid flock configuration")
    if not isinstance(boids, list):
        raise ValueError("boids must be an array")
    if any(
        not isinstance(b, dict)
        or set(b) != {"x", "y", "vx", "vy"}
        or not all(_finite(v) for v in b.values())
        for b in boids
    ):
        raise ValueError("invalid boid")
    model = abmseed.Flock(
        *(config[k] for k in _CONFIG),
        [(b["x"], b["y"], b["vx"], b["vy"]) for b in boids]
    )
    return capture(model)


def fork(record, config):
    restore(record)
    if not isinstance(config, dict) or set(config) != set(_CONFIG):
        raise ValueError("fork needs a complete configuration")
    payload = copy.deepcopy(record["payload"])
    payload["checkpoint"]["config"] = copy.deepcopy(config)
    result = wrap(payload)
    restore(result)
    return result


def regular_schedule(steps, interval):
    if (
        type(steps) is not int
        or not 0 <= steps <= 2**32 - 1
        or type(interval) is not int
        or not 1 <= interval <= 2**32 - 1
    ):
        raise ValueError("invalid steps or interval")
    result = list(range(0, steps + 1, interval))
    if result[-1] != steps:
        result.append(steps)
    return result


def _offsets(values):
    if (
        not isinstance(values, list)
        or not values
        or values[0] != 0
        or any(type(v) is not int or not 0 <= v <= 2**32 - 1 for v in values)
    ):
        raise ValueError("offsets must start at zero and fit in u32")
    if any(a >= b for a, b in zip(values, values[1:])):
        raise ValueError("offsets must be strictly increasing")
    return list(values)


def run(checkpoint, offsets):
    offsets = _offsets(offsets)
    model = restore(checkpoint)
    start = _tick(checkpoint["payload"]["checkpoint"]["tick"])
    if start + offsets[-1] > 2**64 - 1:
        raise ValueError("tick would overflow")
    frames = []
    previous = 0
    for offset in offsets:
        stats = model.step(offset - previous)
        previous = offset
        cp = model.checkpoint()
        if stats["tick"] != start + offset or stats["population"] != len(cp["boids"]):
            raise ValueError("native statistics differ from state")
        frames.append(
            {
                "offset": offset,
                "tick": str(start + offset),
                "population": stats["population"],
                "polarization": stats["polarization"],
                "checkpoint": cp,
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "flock-experiment",
            "engine_version": abmseed.__version__,
            "initial": checkpoint,
            "offsets": offsets,
            "frames": frames,
            "final": capture(model),
        }
    )


def check(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "engine_version",
        "initial",
        "offsets",
        "frames",
        "final",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "flock-experiment"
    ):
        raise ValueError("invalid flock experiment")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["initial"], value["offsets"])) != canonical(record):
        raise ValueError("flock replay differs")
    return value


def final_checkpoint(record):
    return check(record)["final"]


def frames(record):
    return check(record)["frames"]


def snapshot(record, offset):
    value = check(record)
    if type(offset) is not int or offset not in value["offsets"]:
        raise ValueError("offset is not sampled")
    return value["frames"][value["offsets"].index(offset)]


def polarization_series(record):
    return [
        {"offset": f["offset"], "tick": f["tick"], "polarization": f["polarization"]}
        for f in frames(record)
    ]


def agent_trajectory(record, agent):
    value = check(record)
    population = len(value["initial"]["payload"]["checkpoint"]["boids"])
    if type(agent) is not int or not 0 <= agent < population:
        raise ValueError("invalid agent ID")
    return [
        {
            "offset": f["offset"],
            "tick": f["tick"],
            "agent": agent,
            **f["checkpoint"]["boids"][agent],
        }
        for f in value["frames"]
    ]


def _model_at(record, offset):
    frame = snapshot(record, offset)
    return abmseed.Flock.from_checkpoint(frame["checkpoint"])


def neighbors(record, offset, agent):
    model = _model_at(record, offset)
    if type(agent) is not int or not 0 <= agent < len(model.snapshot()):
        raise ValueError("invalid agent ID")
    return model.neighbors(agent)


def _adjacency(record, offset):
    model = _model_at(record, offset)
    population = len(model.snapshot())
    # Native radius checks can differ by direction at floating-point boundaries.
    # Treat either directed observation as an undirected interaction edge.
    adjacency = [set() for _ in range(population)]
    for i in range(population):
        for j in model.neighbors(i):
            adjacency[i].add(j)
            adjacency[j].add(i)
    return [sorted(row) for row in adjacency]


def neighbor_edges(record, offset):
    return [
        [i, j]
        for i, items in enumerate(_adjacency(record, offset))
        for j in items
        if i < j
    ]


def neighbor_counts(record, offset):
    return [
        {"agent": i, "neighbors": len(items)}
        for i, items in enumerate(_adjacency(record, offset))
    ]


def degree_histogram(record, offset):
    counts = Counter(row["neighbors"] for row in neighbor_counts(record, offset))
    return [
        {"neighbors": degree, "agents": count}
        for degree, count in sorted(counts.items())
    ]


def components(record, offset):
    adjacency = _adjacency(record, offset)
    seen = set()
    result = []
    for root in range(len(adjacency)):
        if root in seen:
            continue
        seen.add(root)
        queue = deque([root])
        group = []
        while queue:
            node = queue.popleft()
            group.append(node)
            for neighbor in adjacency[node]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        result.append(sorted(group))
    return result


def isolated(record, offset):
    return [
        row["agent"] for row in neighbor_counts(record, offset) if row["neighbors"] == 0
    ]


def pair_distance(record, offset, a, b):
    frame = snapshot(record, offset)
    cp = frame["checkpoint"]
    boids = cp["boids"]
    n = len(boids)
    if any(type(v) is not int or not 0 <= v < n for v in (a, b)):
        raise ValueError("invalid agent ID")
    space = abmseed.PeriodicSpace2D(cp["config"]["width"], cp["config"]["height"])
    return space.distance(
        [boids[a]["x"], boids[a]["y"]], [boids[b]["x"], boids[b]["y"]]
    )


def nearest(record, offset):
    frame = snapshot(record, offset)
    cp = frame["checkpoint"]
    boids = cp["boids"]
    n = len(boids)
    space = abmseed.PeriodicSpace2D(cp["config"]["width"], cp["config"]["height"])
    result = []
    for i, a in enumerate(boids):
        choices = [
            (space.distance([a["x"], a["y"]], [b["x"], b["y"]]), j)
            for j, b in enumerate(boids)
            if i != j
        ]
        distance, agent = min(choices) if choices else (None, None)
        result.append({"agent": i, "nearest": agent, "distance": distance})
    return result


def speeds(record, offset):
    return [
        {"agent": i, "speed": math.hypot(b["vx"], b["vy"])}
        for i, b in enumerate(snapshot(record, offset)["checkpoint"]["boids"])
    ]


def headings(record, offset):
    result = []
    for i, b in enumerate(snapshot(record, offset)["checkpoint"]["boids"]):
        result.append(
            {
                "agent": i,
                "radians": math.atan2(b["vy"], b["vx"]) if b["vx"] or b["vy"] else None,
            }
        )
    return result


def displacement(record):
    value = check(record)
    initial = value["frames"][0]["checkpoint"]
    final = value["frames"][-1]["checkpoint"]
    space = abmseed.PeriodicSpace2D(
        initial["config"]["width"], initial["config"]["height"]
    )
    return [
        {
            "agent": i,
            "initial": [a["x"], a["y"]],
            "final": [b["x"], b["y"]],
            "minimum_image_distance": space.distance(
                [a["x"], a["y"]], [b["x"], b["y"]]
            ),
        }
        for i, (a, b) in enumerate(zip(initial["boids"], final["boids"]))
    ]


def compare(left, right):
    a, b = check(left), check(right)
    x = a["initial"]["payload"]["checkpoint"]
    y = b["initial"]["payload"]["checkpoint"]
    if (
        a["offsets"] != b["offsets"]
        or x["tick"] != y["tick"]
        or x["boids"] != y["boids"]
        or any(x["config"][k] != y["config"][k] for k in ("width", "height"))
    ):
        raise ValueError(
            "experiments need matching initial boids, tick, dimensions and offsets"
        )
    space = abmseed.PeriodicSpace2D(x["config"]["width"], x["config"]["height"])
    result = []
    for p, q in zip(a["frames"], b["frames"]):
        distances = [
            space.distance([u["x"], u["y"]], [v["x"], v["y"]])
            for u, v in zip(p["checkpoint"]["boids"], q["checkpoint"]["boids"])
        ]
        result.append(
            {
                "offset": p["offset"],
                "tick": p["tick"],
                "baseline_polarization": p["polarization"],
                "treatment_polarization": q["polarization"],
                "polarization_delta": q["polarization"] - p["polarization"],
                "mean_minimum_image_distance": (
                    math.fsum(distances) / len(distances) if distances else None
                ),
            }
        )
    return {
        "baseline_digest": left["digest"],
        "treatment_digest": right["digest"],
        "frames": result,
    }


def write_series(record, output):
    value = check(record)
    fields = ("offset", "tick", "population", "polarization")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for f in value["frames"]:
        writer.writerow({k: f[k] for k in fields})


def write_agents(record, output):
    value = check(record)
    fields = ("offset", "tick", "agent", "x", "y", "vx", "vy")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for f in value["frames"]:
        for i, b in enumerate(f["checkpoint"]["boids"]):
            writer.writerow({"offset": f["offset"], "tick": f["tick"], "agent": i, **b})


def main():
    singles = {
        "check": check,
        "final": final_checkpoint,
        "frames": frames,
        "polarization": polarization_series,
        "displacement": displacement,
    }
    offset_commands = {
        "snapshot": snapshot,
        "edges": neighbor_edges,
        "degrees": neighbor_counts,
        "degree-histogram": degree_histogram,
        "components": components,
        "isolated": isolated,
        "nearest": nearest,
        "speeds": speeds,
        "headings": headings,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(singles) | set(offset_commands) | {
        "initial",
        "fork",
        "schedule",
        "run",
        "agent",
        "neighbors",
        "distance",
        "compare",
        "series-csv",
        "agents-csv",
    }:
        raise SystemExit("usage: python -m tools.experiment.flock_experiment COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "initial":
        result = initial(data["config"], data["boids"])
    elif command == "fork":
        result = fork(data["checkpoint"], data["config"])
    elif command == "schedule":
        result = regular_schedule(data["steps"], data["interval"])
    elif command == "run":
        result = run(data["checkpoint"], data["offsets"])
    elif command in offset_commands:
        result = offset_commands[command](data["record"], data["offset"])
    elif command == "agent":
        result = agent_trajectory(data["record"], data["agent"])
    elif command == "neighbors":
        result = neighbors(data["record"], data["offset"], data["agent"])
    elif command == "distance":
        result = pair_distance(data["record"], data["offset"], data["a"], data["b"])
    elif command == "compare":
        result = compare(data["baseline"], data["treatment"])
    elif command == "series-csv":
        write_series(data, sys.stdout)
        return
    elif command == "agents-csv":
        write_agents(data, sys.stdout)
        return
    else:
        result = singles[command](data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
