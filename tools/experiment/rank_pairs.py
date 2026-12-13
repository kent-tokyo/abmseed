"""Select trials with the largest absolute paired difference.

Read comparison JSON from stdin. Null differences are excluded; ties retain
input order. The output is JSON Lines records that can be sent to batch_replay.
The seed and recorded shares are validated, and each delta must match the
recorded shares. Selection does not replay or authenticate the comparison.
These are exploratory selections, not confidence intervals or significance tests.
"""
import argparse
import json
import sys
from .digest import load_json
from .validation import canonical_seeds, finite_number
import abmseed


def select(comparison, limit):
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be positive")
    if comparison["version"] != abmseed.__version__:
        raise ValueError("comparison engine version differs from installed version")
    eligible = []
    for pair in comparison["pairs"]:
        canonical_seeds([pair["seed"]])
        try:
            baseline = pair["baseline"]["same_neighbor_share"]
            treatment = pair["treatment"]["same_neighbor_share"]
        except (KeyError, TypeError):
            raise ValueError("pair must contain both neighbor shares") from None
        for share in (baseline, treatment):
            if share is not None and (not finite_number(share) or not 0 <= share <= 1):
                raise ValueError("neighbor share must be between 0 and 1 or null")
        value = pair["delta"]
        expected = treatment - baseline if baseline is not None and treatment is not None else None
        if value is not None and (not finite_number(value) or not -1 <= value <= 1):
            raise ValueError("delta must be between -1 and 1 or null")
        if value != expected:
            raise ValueError("delta differs from the recorded shares")
        if value is not None:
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
