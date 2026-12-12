"""Create, resume, inspect and fork atomic multi-seed checkpoint files."""

import argparse
import json
import sys
from . import checkpoint_batch as batch
from . import checkpoint_batch_storage as storage


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("output")
    for name, default in (
        ("width", 32),
        ("height", 32),
        ("density", 80),
        ("threshold", 40),
    ):
        create.add_argument("--" + name, type=int, default=default)
    create.add_argument("--seeds", type=int, nargs="+", required=True)
    resume = commands.add_parser("resume")
    resume.add_argument("path")
    resume.add_argument("--target", type=int, required=True)
    resume.add_argument("--interval", type=int, required=True)
    fork = commands.add_parser("fork")
    fork.add_argument("input")
    fork.add_argument("output")
    fork.add_argument("--threshold", type=int, required=True)
    show = commands.add_parser("summary")
    show.add_argument("path")
    args = parser.parse_args(argv)
    if args.command == "create":
        storage.save(
            args.output,
            batch.create(
                args.width, args.height, args.density, args.threshold, args.seeds
            ),
        )
        return
    if args.command == "fork":
        storage.save(args.output, batch.fork(storage.load(args.input), args.threshold))
        return
    result = (
        storage.resume(args.path, args.target, args.interval)
        if args.command == "resume"
        else batch.summarize(storage.load(args.path))
    )
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
