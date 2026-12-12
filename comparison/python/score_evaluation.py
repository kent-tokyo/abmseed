"""Summarize independent participant trials without including answers or names."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median

TOOLS = {"abmseed", "modelly"}


def score(path: Path):
    participants = {}
    with path.open(newline="") as source:
        for row in csv.DictReader(source):
            participant = row["participant"].strip()
            by_tool = participants.setdefault(participant, {})
            tool = row["tool"]
            if not participant or tool not in TOOLS or tool in by_tool:
                raise ValueError("each participant must have at most one trial per known tool")
            outcome = row["outcome"]
            if outcome not in {"pass", "fail", "abandoned"}:
                raise ValueError("use pass, fail, or abandoned for outcome")
            duration = float(row["seconds"])
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError("duration must be finite and positive")
            case = row["case"]
            order = int(row["order"])
            if case not in {"A", "B"} or order not in {1, 2}:
                raise ValueError("use case A or B and order 1 or 2")
            by_tool[tool] = (outcome, duration, case, order)

    for by_tool in participants.values():
        if by_tool.keys() != TOOLS:
            raise ValueError("supply both trials per participant, including abandoned trials")
        first, second = by_tool.values()
        if first[2] == second[2] or first[3] == second[3]:
            raise ValueError("each participant must use both cases and both trial positions")

    correct_in_time = sum(
        trials["abmseed"][0] == "pass" and trials["abmseed"][1] <= 900
        for trials in participants.values()
    )
    both_correct = [
        trials for trials in participants.values()
        if all(result[0] == "pass" for result in trials.values())
    ]
    medians = {tool: median(trials[tool][1] for trials in both_correct) for tool in sorted(TOOLS)} if both_correct else {}
    reduction = 1 - medians["abmseed"] / medians["modelly"] if medians else None
    return {
        "participants": len(participants),
        "abmseed_correct_within_15_min": correct_in_time,
        "correct_in_both": len(both_correct),
        "abandoned": {
            tool: sum(trials[tool][0] == "abandoned" for trials in participants.values())
            for tool in sorted(TOOLS)
        },
        "median_seconds_for_both_correct": medians,
        "time_reduction": reduction,
        "target_met": (
            len(participants) == 5 and correct_in_time >= 4 and
            reduction is not None and reduction >= 0.3
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.trials), indent=2))
    except (KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
