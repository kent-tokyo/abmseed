"""Select trials with the largest absolute paired difference.

Read comparison JSON from stdin. Null differences are excluded; ties retain
input order. The output is JSON Lines records that can be sent to batch_replay.
These are exploratory selections, not confidence intervals or significance tests.
"""
import argparse
import json
import math
import sys
from .digest import load_json
import abmseed


def select(comparison, limit):
    if limit < 1:
        raise ValueError("limit must be positive")
    if comparison["version"] != abmseed.__version__:
        raise ValueError("comparison engine version differs from installed version")
    eligible = []
    for pair in comparison["pairs"]:
        value = pair["delta"]
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("delta must be finite or null")
            eligible.append(pair)
    eligible.sort(key=lambda p: -abs(p["delta"]))
    return [abmseed.create_record(comparison["width"], comparison["height"], comparison["density"],
                                 comparison["thresholds"], int(pair["seed"]), comparison["steps"])
            for pair in eligible[:limit]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args(argv)
    for record in select(load_json(sys.stdin), args.limit):
        print(json.dumps(record, allow_nan=False))


if __name__ == "__main__":
    main()
