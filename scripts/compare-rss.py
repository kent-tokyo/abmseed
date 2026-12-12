"""Measure peak resident memory in fresh processes."""
import argparse
import csv
import os
import platform
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--engines", nargs="+", required=True)
    parser.add_argument("--prefix", action="append", default=[])
    parser.add_argument("--suffix", action="append", default=[])
    args = parser.parse_args()
    multiplier = {"Darwin": 1, "Linux": 1024}.get(platform.system())
    if multiplier is None:
        parser.error("peak RSS units are supported on macOS and Linux")
    executable = str(args.executable.resolve(strict=True))
    writer = csv.writer(sys.stdout)
    writer.writerow(("engine", "peak_rss_bytes"))
    file_actions = [(os.POSIX_SPAWN_OPEN, 1, os.devnull, os.O_WRONLY, 0)]
    for engine in args.engines:
        command = [executable, *args.prefix, engine, *args.suffix]
        pid = os.posix_spawn(executable, command, os.environ, file_actions=file_actions)
        _, status, usage = os.wait4(pid, 0)
        if os.waitstatus_to_exitcode(status) != 0:
            raise SystemExit(f"benchmark failed: {engine}")
        writer.writerow((engine, usage.ru_maxrss * multiplier))


if __name__ == "__main__":
    main()
