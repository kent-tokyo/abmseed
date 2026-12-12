"""Attach source provenance to a record or replay a provenance envelope.

Create reads a record from stdin. Replay checks compatibility and runs the
model. The revision and dirty flag are supplied by the caller and are not
proof of the executable's source. Save changes separately for dirty trees.
"""
import argparse
import json
import sys
from .digest import load_json
import abmseed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--revision", required=True, help="Full Git object ID")
    create.add_argument("--dirty", action="store_true")
    commands.add_parser("replay")
    args = parser.parse_args(argv)
    data = load_json(sys.stdin)
    if args.command == "create":
        result = abmseed.create_envelope(data, args.revision, args.dirty)
    else:
        result = abmseed.replay_envelope(data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
