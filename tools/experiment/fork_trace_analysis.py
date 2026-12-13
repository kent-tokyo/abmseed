"""Record, replay and analyze paired Schelling fork decisions.

Each frame records decisions before the tick is applied, with the resulting
absolute tick as canonical decimal text. Queries replay the complete artifact
against the installed engine before returning results. Archives can be large.
"""

import csv
import json
import sys
from collections import Counter

from .checkpoint_steps import check_tick_advance
from . import checkpoint_fork_record
from .digest import canonical, load_json, verify, wrap
from .schelling_checkpoint import capture, restore


def create(fork_record, steps):
    if type(steps) is not int or not 0 <= steps <= 2**32 - 1:
        raise ValueError("steps must fit in u32")
    fork = checkpoint_fork_record.inspect(fork_record)
    initial = fork["original"]["payload"]["checkpoint"]
    start = int(initial["tick"])
    check_tick_advance(start, steps)
    left, right = restore(fork["original"]), restore(fork["branch"])
    frames = []
    for offset in range(1, steps + 1):
        a, b = left.step_traced(), right.step_traced()
        if len(a) != len(b) or any(x["id"] != y["id"] for x, y in zip(a, b)):
            raise ValueError("agent populations or order differ")
        frames.append(
            {
                "tick": str(start + offset),
                "pairs": [{"baseline": x, "treatment": y} for x, y in zip(a, b)],
            }
        )
    return wrap(
        {
            "format_version": 1,
            "kind": "schelling-fork-trace",
            "fork_record": fork_record,
            "steps": steps,
            "frames": frames,
            "baseline_final": capture(left),
            "treatment_final": capture(right),
        }
    )


def check(record):
    payload = verify(record)
    fields = {
        "format_version",
        "kind",
        "fork_record",
        "steps",
        "frames",
        "baseline_final",
        "treatment_final",
    }
    if (
        not isinstance(payload, dict)
        or set(payload) != fields
        or type(payload["format_version"]) is not int
        or payload["format_version"] != 1
        or payload["kind"] != "schelling-fork-trace"
    ):
        raise ValueError("invalid fork trace")
    if canonical(create(payload["fork_record"], payload["steps"])) != canonical(record):
        raise ValueError("trace differs from engine replay")
    return payload


def _rows(record):
    data = check(record)
    return [
        {
            "tick": frame["tick"],
            "baseline": pair["baseline"],
            "treatment": pair["treatment"],
        }
        for frame in data["frames"]
        for pair in frame["pairs"]
    ]


def differences(record):
    return [row for row in _rows(record) if row["baseline"] != row["treatment"]]


def agent_timeline(record, agent_id):
    data = check(record)
    initial = data["fork_record"]["payload"]["original"]["payload"]["checkpoint"]
    if type(agent_id) is not int or not 0 <= agent_id < len(initial["positions"]):
        raise ValueError("agent ID must identify an agent")
    return [
        {"tick": frame["tick"], **frame["pairs"][agent_id]} for frame in data["frames"]
    ]


def tick_decisions(record, tick):
    data = check(record)
    if (
        not isinstance(tick, str)
        or not tick.isascii()
        or not tick.isdecimal()
        or str(int(tick)) != tick
        or int(tick) >= 2**64
    ):
        raise ValueError("tick must be canonical u64 text")
    matching = [frame for frame in data["frames"] if frame["tick"] == tick]
    if not matching:
        raise ValueError("tick is not present in trace")
    return matching[0]


def first_decision(record):
    return next((r for r in _rows(record) if r["baseline"] != r["treatment"]), None)


def _destination(decision):
    return decision["target"] if decision["moved"] else decision["from"]


def first_movement(record):
    return next(
        (
            r
            for r in _rows(record)
            if _destination(r["baseline"]) != _destination(r["treatment"])
        ),
        None,
    )


def happiness_differences(record):
    return [
        r
        for r in _rows(record)
        if r["baseline"]["unhappy"] != r["treatment"]["unhappy"]
    ]


def proposal_differences(record):
    return [
        r for r in _rows(record) if r["baseline"]["target"] != r["treatment"]["target"]
    ]


def movement_differences(record):
    return [
        r for r in _rows(record) if r["baseline"]["moved"] != r["treatment"]["moved"]
    ]


def position_differences(record):
    return [r for r in _rows(record) if r["baseline"]["from"] != r["treatment"]["from"]]


def same_count_differences(record):
    return [r for r in _rows(record) if r["baseline"]["same"] != r["treatment"]["same"]]


def occupied_count_differences(record):
    return [
        r
        for r in _rows(record)
        if r["baseline"]["occupied"] != r["treatment"]["occupied"]
    ]


def agent_summary(record):
    data = check(record)
    cp = data["fork_record"]["payload"]["original"]["payload"]["checkpoint"]
    result = [
        {
            "id": i,
            "decision_differences": 0,
            "baseline_moves": 0,
            "treatment_moves": 0,
            "baseline_unhappy": 0,
            "treatment_unhappy": 0,
        }
        for i in range(len(cp["positions"]))
    ]
    for frame in data["frames"]:
        for pair in frame["pairs"]:
            a, b = pair["baseline"], pair["treatment"]
            row = result[a["id"]]
            row["decision_differences"] += a != b
            row["baseline_moves"] += a["moved"]
            row["treatment_moves"] += b["moved"]
            row["baseline_unhappy"] += a["unhappy"]
            row["treatment_unhappy"] += b["unhappy"]
    return result


def tick_summary(record):
    data = check(record)
    result = []
    for frame in data["frames"]:
        pairs = frame["pairs"]
        result.append(
            {
                "tick": frame["tick"],
                "decision_differences": sum(
                    p["baseline"] != p["treatment"] for p in pairs
                ),
                "baseline_moves": sum(p["baseline"]["moved"] for p in pairs),
                "treatment_moves": sum(p["treatment"]["moved"] for p in pairs),
                "baseline_unhappy": sum(p["baseline"]["unhappy"] for p in pairs),
                "treatment_unhappy": sum(p["treatment"]["unhappy"] for p in pairs),
            }
        )
    return result


def collisions(record):
    data = check(record)
    result = []
    for frame in data["frames"]:
        for side in ("baseline", "treatment"):
            counts = Counter(
                pair[side]["target"]
                for pair in frame["pairs"]
                if pair[side]["target"] is not None
            )
            result.extend(
                {
                    "tick": frame["tick"],
                    "side": side,
                    "target": target,
                    "proposals": count,
                }
                for target, count in sorted(counts.items())
                if count > 1
            )
    return result


def _heatmap(record, side, mode):
    if side not in ("baseline", "treatment"):
        raise ValueError("side must be baseline or treatment")
    data = check(record)
    cp = data["fork_record"]["payload"]["original"]["payload"]["checkpoint"]
    counts = [0] * (cp["width"] * cp["height"])
    for frame in data["frames"]:
        for pair in frame["pairs"]:
            decision = pair[side]
            if mode == "origin":
                counts[decision["from"]] += 1
            elif mode == "proposal" and decision["target"] is not None:
                counts[decision["target"]] += 1
            elif mode == "arrival" and decision["moved"]:
                counts[decision["target"]] += 1
    width = cp["width"]
    return [counts[y * width : (y + 1) * width] for y in range(cp["height"])]


def origin_heatmap(record, side):
    return _heatmap(record, side, "origin")


def proposal_heatmap(record, side):
    return _heatmap(record, side, "proposal")


def arrival_heatmap(record, side):
    return _heatmap(record, side, "arrival")


def final_states(record):
    data = check(record)
    return {"baseline": data["baseline_final"], "treatment": data["treatment_final"]}


def write_csv(record, output):
    rows = _rows(record)
    fields = ["tick", "agent_id"] + [
        f"{side}_{field}"
        for side in ("baseline", "treatment")
        for field in ("from", "same", "occupied", "unhappy", "target", "moved")
    ]
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        result = {"tick": row["tick"], "agent_id": row["baseline"]["id"]}
        for side in ("baseline", "treatment"):
            result.update(
                {
                    f"{side}_{field}": row[side][field]
                    for field in (
                        "from",
                        "same",
                        "occupied",
                        "unhappy",
                        "target",
                        "moved",
                    )
                }
            )
        writer.writerow(result)


def main():
    simple = {
        "check": check,
        "differences": differences,
        "first-decision": first_decision,
        "first-movement": first_movement,
        "happiness-differences": happiness_differences,
        "proposal-differences": proposal_differences,
        "movement-differences": movement_differences,
        "position-differences": position_differences,
        "same-differences": same_count_differences,
        "occupied-differences": occupied_count_differences,
        "agent-summary": agent_summary,
        "tick-summary": tick_summary,
        "collisions": collisions,
        "final": final_states,
    }
    heatmaps = {
        "origin-heatmap": origin_heatmap,
        "proposal-heatmap": proposal_heatmap,
        "arrival-heatmap": arrival_heatmap,
    }
    commands = set(simple) | set(heatmaps) | {"create", "agent", "tick", "csv"}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.fork_trace_analysis COMMAND"
        )
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "create":
        result = create(data["fork_record"], data["steps"])
    elif command == "agent":
        result = agent_timeline(data["trace"], data["agent_id"])
    elif command == "tick":
        result = tick_decisions(data["trace"], data["tick"])
    elif command == "csv":
        write_csv(data, sys.stdout)
        return
    elif command in heatmaps:
        result = heatmaps[command](data["trace"], data["side"])
    else:
        result = simple[command](data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
