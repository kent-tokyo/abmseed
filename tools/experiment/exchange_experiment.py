"""Replayable sampled experiments and wealth analysis for Exchange.

All balance changes are net differences between sampled states, not observed
transfer paths. Tick and seed values use decimal strings in saved artifacts.
"""

import copy
import csv
import json
import math
import sys
from collections import Counter

import abmseed
from .digest import canonical, load_json, verify, wrap


def _u64(value, name):
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError(f"{name} must be canonical decimal text")
    else:
        raise ValueError(f"{name} must be an integer or canonical decimal text")
    if not 0 <= number < 2**64:
        raise ValueError(f"{name} must fit in u64")
    return str(number)


def capture(model):
    return wrap(
        {
            "format_version": 1,
            "kind": "exchange-checkpoint",
            "checkpoint": model.checkpoint(),
        }
    )


def restore(record):
    payload = verify(record)
    if (
        not isinstance(payload, dict)
        or set(payload) != {"format_version", "kind", "checkpoint"}
        or type(payload["format_version"]) is not int
        or payload["format_version"] != 1
        or payload["kind"] != "exchange-checkpoint"
    ):
        raise ValueError("invalid exchange checkpoint")
    cp = payload["checkpoint"]
    if not isinstance(cp, dict) or set(cp) != {
        "format_version",
        "engine_version",
        "balances",
        "minimum",
        "seed",
        "tick",
    }:
        raise ValueError("invalid exchange checkpoint fields")
    for field in ("minimum", "seed", "tick"):
        if type(cp[field]) is not str or _u64(cp[field], field) != cp[field]:
            raise ValueError("checkpoint u64 fields must be canonical strings")
    return abmseed.Exchange.from_checkpoint(cp)


def initial(population, minimum, seed):
    if type(population) is not int or not 2 <= population <= 4_194_304:
        raise ValueError("population is out of range")
    minimum, seed = _u64(minimum, "minimum"), _u64(seed, "seed")
    if int(minimum) == 0:
        raise ValueError("minimum must be positive")
    return capture(abmseed.Exchange(population, int(minimum), int(seed)))


def fork(record, minimum):
    restore(record)
    minimum = _u64(minimum, "minimum")
    if int(minimum) == 0:
        raise ValueError("minimum must be positive")
    payload = copy.deepcopy(record["payload"])
    payload["checkpoint"]["minimum"] = minimum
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
        raise ValueError(
            "steps and interval must fit in u32; interval must be positive"
        )
    offsets = list(range(0, steps + 1, interval))
    if offsets[-1] != steps:
        offsets.append(steps)
    return offsets


def _offsets(values):
    if (
        not isinstance(values, list)
        or not values
        or values[0] != 0
        or any(type(x) is not int or not 0 <= x <= 2**32 - 1 for x in values)
    ):
        raise ValueError("offsets must be u32 integers beginning at zero")
    if any(a >= b for a, b in zip(values, values[1:])):
        raise ValueError("offsets must be strictly increasing")
    return list(values)


def run(checkpoint, offsets):
    offsets = _offsets(offsets)
    model = restore(checkpoint)
    initial_cp = checkpoint["payload"]["checkpoint"]
    start = int(initial_cp["tick"])
    if start + offsets[-1] > 2**64 - 1:
        raise ValueError("tick would overflow")
    expected_total = 10 * len(initial_cp["balances"])
    frames = []
    previous = 0
    for offset in offsets:
        stats = model.step(offset - previous)
        balances = list(model.balances())
        previous = offset
        if (
            sum(balances) != expected_total
            or stats["total"] != expected_total
            or stats["tick"] != start + offset
            or stats["empty"] != balances.count(0)
        ):
            raise ValueError("native exchange conservation or statistics differ")
        frames.append(
            {
                "offset": offset,
                "tick": str(start + offset),
                "balances": balances,
                "total": str(stats["total"]),
                "empty": stats["empty"],
                "gini": stats["gini"],
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "exchange-experiment",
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
        or value["kind"] != "exchange-experiment"
    ):
        raise ValueError("invalid exchange experiment")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["initial"], value["offsets"])) != canonical(record):
        raise ValueError("exchange replay differs")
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


def gini_series(record):
    return [
        {"tick": f["tick"], "offset": f["offset"], "gini": f["gini"]}
        for f in frames(record)
    ]


def empty_series(record):
    return [
        {"tick": f["tick"], "offset": f["offset"], "empty": f["empty"]}
        for f in frames(record)
    ]


def agent_trajectory(record, agent):
    value = check(record)
    count = len(value["initial"]["payload"]["checkpoint"]["balances"])
    if type(agent) is not int or not 0 <= agent < count:
        raise ValueError("invalid agent ID")
    return [
        {"tick": f["tick"], "offset": f["offset"], "balance": f["balances"][agent]}
        for f in value["frames"]
    ]


def histogram(record, offset):
    counts = Counter(snapshot(record, offset)["balances"])
    return [
        {"balance": balance, "agents": count}
        for balance, count in sorted(counts.items())
    ]


def ranks(record, offset):
    values = snapshot(record, offset)["balances"]
    ordered = sorted(range(len(values)), key=lambda i: (values[i], i))
    result = [None] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        rank = (start + 1 + end) / 2
        for index in ordered[start:end]:
            result[index] = {"agent": index, "balance": values[index], "rank": rank}
        start = end
    return result


def quantile(record, offset, probability):
    if type(probability) not in (int, float) or not 0 <= probability <= 1:
        raise ValueError("probability must be between zero and one")
    values = sorted(snapshot(record, offset)["balances"])
    position = (len(values) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def lorenz_curve(record, offset):
    values = sorted(snapshot(record, offset)["balances"])
    total = sum(values)
    count = len(values)
    cumulative = 0
    result = [
        {"agents": 0, "population_share": 0.0, "wealth": "0", "wealth_share": 0.0}
    ]
    for index, balance in enumerate(values, 1):
        cumulative += balance
        result.append(
            {
                "agents": index,
                "population_share": index / count,
                "wealth": str(cumulative),
                "wealth_share": cumulative / total,
            }
        )
    return result


def _share(record, offset, count, top):
    values = sorted(snapshot(record, offset)["balances"])
    if type(count) is not int or not 0 <= count <= len(values):
        raise ValueError("count must be between zero and population")
    chosen = (
        values[len(values) - count :]
        if top and count
        else values[:count] if not top else []
    )
    return sum(chosen) / sum(values)


def top_share(record, offset, count):
    return _share(record, offset, count, True)


def bottom_share(record, offset, count):
    return _share(record, offset, count, False)


def below(record, offset, limit):
    limit = int(_u64(limit, "limit"))
    return [
        i
        for i, balance in enumerate(snapshot(record, offset)["balances"])
        if balance < limit
    ]


def net_changes(record):
    value = check(record)
    before = value["frames"][0]["balances"]
    after = value["frames"][-1]["balances"]
    return [
        {"agent": i, "initial": a, "final": b, "net_change": b - a}
        for i, (a, b) in enumerate(zip(before, after))
    ]


def compare(left, right):
    a, b = check(left), check(right)
    first, second = (
        a["initial"]["payload"]["checkpoint"],
        b["initial"]["payload"]["checkpoint"],
    )
    if a["offsets"] != b["offsets"] or any(
        first[k] != second[k] for k in ("seed", "tick", "balances")
    ):
        raise ValueError(
            "experiments need matching initial state, seed, tick and offsets"
        )
    result = []
    for x, y in zip(a["frames"], b["frames"]):
        diff = [v - u for u, v in zip(x["balances"], y["balances"])]
        result.append(
            {
                "offset": x["offset"],
                "tick": x["tick"],
                "baseline_gini": x["gini"],
                "treatment_gini": y["gini"],
                "gini_delta": y["gini"] - x["gini"],
                "different_agents": sum(d != 0 for d in diff),
                "mean_absolute_balance_difference": math.fsum(abs(d) for d in diff)
                / len(diff),
            }
        )
    return {
        "baseline_digest": left["digest"],
        "treatment_digest": right["digest"],
        "frames": result,
    }


def write_series(record, output):
    value = check(record)
    fields = ("offset", "tick", "total", "empty", "gini")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for frame in value["frames"]:
        writer.writerow({key: frame[key] for key in fields})


def write_agents(record, output):
    value = check(record)
    fields = ("offset", "tick", "agent", "balance")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for frame in value["frames"]:
        for agent, balance in enumerate(frame["balances"]):
            writer.writerow(
                {
                    "offset": frame["offset"],
                    "tick": frame["tick"],
                    "agent": agent,
                    "balance": balance,
                }
            )


def main():
    singles = {
        "check": check,
        "final": final_checkpoint,
        "frames": frames,
        "gini": gini_series,
        "empty": empty_series,
        "net-changes": net_changes,
    }
    offsets = {
        "snapshot": snapshot,
        "histogram": histogram,
        "ranks": ranks,
        "lorenz": lorenz_curve,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(singles) | set(offsets) | {
        "initial",
        "fork",
        "schedule",
        "run",
        "agent",
        "quantile",
        "top-share",
        "bottom-share",
        "below",
        "compare",
        "series-csv",
        "agents-csv",
    }:
        raise SystemExit(
            "usage: python -m tools.experiment.exchange_experiment COMMAND"
        )
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "initial":
        result = initial(data["population"], data["minimum"], data["seed"])
    elif command == "fork":
        result = fork(data["checkpoint"], data["minimum"])
    elif command == "schedule":
        result = regular_schedule(data["steps"], data["interval"])
    elif command == "run":
        result = run(data["checkpoint"], data["offsets"])
    elif command in offsets:
        result = offsets[command](data["record"], data["offset"])
    elif command == "agent":
        result = agent_trajectory(data["record"], data["agent"])
    elif command == "quantile":
        result = quantile(data["record"], data["offset"], data["probability"])
    elif command == "top-share":
        result = top_share(data["record"], data["offset"], data["count"])
    elif command == "bottom-share":
        result = bottom_share(data["record"], data["offset"], data["count"])
    elif command == "below":
        result = below(data["record"], data["offset"], data["limit"])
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
