"""Compare the conditions in a homogeneous set of JSON Lines records.

Each record is replayed first to validate version, algorithm and fingerprint.
The comparison uses the same seed order, including duplicates. It reports the
engine's paired bootstrap interval and may be expensive for large experiments.
"""
import io
import json
import sys
import abmseed
from .digest import load_json


FIELDS = ("width", "height", "density", "thresholds", "steps")


def compare(records):
    if not records:
        raise ValueError("at least one record is required")
    first = records[0]
    for index, record in enumerate(records, 1):
        if any(record[field] != first[field] for field in FIELDS):
            raise ValueError(f"line {index}: inconsistent experiment conditions")
        try:
            abmseed.replay_record(record)
        except ValueError as exc:
            raise ValueError(f"line {index}: {exc}") from exc
    return abmseed.compare(first["width"], first["height"], first["density"], first["thresholds"],
                           [int(record["seed"]) for record in records], first["steps"])


def main():
    records = []
    for number, line in enumerate(sys.stdin, 1):
        try:
            records.append(load_json(io.StringIO(line)))
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    json.dump(compare(records), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
