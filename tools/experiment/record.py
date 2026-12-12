"""Create and replay portable Schelling experiment records.

Run from the repository root after installing the abmseed wheel. The JSON on
stdout is suitable for redirecting to a file and passing to the replay command.
"""
import argparse
import json
import sys
from .digest import load_json

import abmseed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Create a replayable record")
    for name, default in (("width", 32), ("height", 32), ("density", 80),
                          ("steps", 30), ("seed", 17)):
        create.add_argument("--" + name, type=int, default=default)
    create.add_argument("--thresholds", nargs=2, type=int, default=[30, 40])
    replay = commands.add_parser("replay", help="Replay a record from stdin")
    args = parser.parse_args(argv)
    if args.command == "create":
        result = abmseed.create_record(args.width, args.height, args.density,
                                       args.thresholds, args.seed, args.steps)
    else:
        result = abmseed.replay_record(load_json(sys.stdin))
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
