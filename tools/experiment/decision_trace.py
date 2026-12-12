"""Stream per-agent decision differences for a replayable experiment record.

Each JSON Lines row has the tick and matching baseline/treatment decisions.
Only differences are emitted. Replays the record first to validate its version
and initial fingerprint. Large runs produce large output and run twice.
"""
import json
import sys
from .digest import load_json
import abmseed


def differences(record):
    abmseed.replay_record(record)
    width, height, density = (record[k] for k in ("width", "height", "density"))
    baseline, treatment = record["thresholds"]
    seed = int(record["seed"])
    left = abmseed.Schelling(width, height, density, baseline, seed)
    right = abmseed.Schelling(width, height, density, treatment, seed)
    for tick in range(1, record["steps"] + 1):
        a, b = left.step_traced(), right.step_traced()
        if len(a) != len(b):
            raise ValueError("agent populations diverged")
        for x, y in zip(a, b):
            if x["id"] != y["id"]:
                raise ValueError("agent order diverged")
            if x != y:
                yield {"tick": tick, "baseline": x, "treatment": y}


def main():
    for row in differences(load_json(sys.stdin)):
        print(json.dumps(row, allow_nan=False))


if __name__ == "__main__":
    main()
