"""Generate a self-contained visual replay from a checked checkpoint fork.

The simulations run during generation; the HTML displays saved frames offline.
The embedded fork digest detects changes to the original record only when
verified separately. It does not authenticate this HTML or its contents.
"""

import json
from pathlib import Path
import sys

from .checkpoint_steps import check_tick_advance
from .checkpoint_fork_record import inspect
from .digest import load_json
from .schelling_checkpoint import capture, restore


def build(fork_record, steps):
    if type(steps) is not int or not 0 <= steps <= 2**32 - 1:
        raise ValueError("steps must fit in u32")
    fork = inspect(fork_record)
    initial = fork["original"]["payload"]["checkpoint"]
    start = int(initial["tick"])
    check_tick_advance(start, steps)
    left, right = restore(fork["original"]), restore(fork["branch"])
    frames = []

    def frame(tick, a, b):
        return {
            "tick": str(tick),
            "baseline_cells": list(left.snapshot()),
            "treatment_cells": list(right.snapshot()),
            "baseline_positions": list(left.agent_positions()),
            "treatment_positions": list(right.agent_positions()),
            "baseline_decisions": a,
            "treatment_decisions": b,
        }

    frames.append(frame(start, [], []))
    first_decision = first_movement = None
    different_frames = []
    for offset in range(1, steps + 1):
        a, b = left.step_traced(), right.step_traced()
        if len(a) != len(b) or any(x["id"] != y["id"] for x, y in zip(a, b)):
            raise ValueError("agent populations or order differ")
        differing = [x["id"] for x, y in zip(a, b) if x != y]
        if differing:
            different_frames.append(offset)
            if first_decision is None:
                first_decision = {"frame": offset, "agent": differing[0]}
        for x, y in zip(a, b):
            dest_a = x["target"] if x["moved"] else x["from"]
            dest_b = y["target"] if y["moved"] else y["from"]
            if first_movement is None and dest_a != dest_b:
                first_movement = {"frame": offset, "agent": x["id"]}
        frames.append(frame(start + offset, a, b))
    return {
        "format_version": 1,
        "kind": "fork-replay-html",
        "engine_version": initial["engine_version"],
        "width": initial["width"],
        "height": initial["height"],
        "seed": initial["seed"],
        "baseline_threshold": initial["threshold"],
        "treatment_threshold": fork["threshold"],
        "fork_digest": fork_record["digest"],
        "fork_record": fork_record,
        "steps": steps,
        "first_decision": first_decision,
        "first_movement": first_movement,
        "different_frames": different_frames,
        "frames": frames,
        "baseline_final": capture(left),
        "treatment_final": capture(right),
    }


def render(fork_record, steps):
    data = build(fork_record, steps)
    source = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    source = (
        source.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    )
    template = (
        Path(__file__)
        .with_name("fork_replay_template.html")
        .read_text(encoding="utf-8")
    )
    if template.count("__REPLAY_DATA__") != 1:
        raise ValueError("invalid replay template")
    return template.replace("__REPLAY_DATA__", source)


def main():
    data = load_json(sys.stdin)
    sys.stdout.write(render(data["fork_record"], data["steps"]))


if __name__ == "__main__":
    main()
