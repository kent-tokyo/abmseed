"""Replay JSON Lines records from stdin and write records with results.

Processing is streaming and stops on the first invalid line. Earlier output
may already have been written, so retain it only after a successful exit.
"""
import io
import json
import sys
import abmseed
from .digest import load_json


def main():
    for number, line in enumerate(sys.stdin, 1):
        try:
            record = load_json(io.StringIO(line))
            result = abmseed.replay_record(record)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"line {number}: {exc}") from exc
        print(json.dumps({"record": record, "result": result}, allow_nan=False))


if __name__ == "__main__":
    main()
