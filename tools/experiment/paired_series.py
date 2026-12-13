"""Export paired observations at fixed relative steps as CSV.

A replayable record is read from stdin and validated first. A partial final
interval is included, and a zero-step record produces only the CSV header.
Values are generated from the same initial seed in both conditions.
"""
import argparse
import csv
import json
import sys
from .digest import load_json
import abmseed


FIELDS = ("tick", "baseline_share", "treatment_share", "baseline_unhappy", "treatment_unhappy", "baseline_moves", "treatment_moves")


def write_series(record, interval, output):
    if type(interval) is not int or not 1 <= interval <= 2**32 - 1:
        raise ValueError("interval must be positive")
    abmseed.replay_record(record)
    models = [abmseed.Schelling(record["width"], record["height"], record["density"], threshold,
                                int(record["seed"])) for threshold in record["thresholds"]]
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    current = 0
    while current < record["steps"]:
        advance = min(interval, record["steps"] - current)
        a, b = (model.step(advance) for model in models)
        current += advance
        writer.writerow({"tick": current, "baseline_share": a["same_neighbor_share"],
                         "treatment_share": b["same_neighbor_share"], "baseline_unhappy": a["unhappy_count"],
                         "treatment_unhappy": b["unhappy_count"], "baseline_moves": a["moves"],
                         "treatment_moves": b["moves"]})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=int, default=1)
    args = parser.parse_args(argv)
    write_series(load_json(sys.stdin), args.interval, sys.stdout)


if __name__ == "__main__":
    main()
