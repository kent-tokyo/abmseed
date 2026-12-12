"""Generate JSON Lines experiment records for explicit decimal seeds.

The input is a JSON array of unsigned 64-bit integers or decimal strings.
Each line of output is a complete record and preserves the input seed order.
"""
import argparse
import json
import sys
import abmseed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in (("width", 32), ("height", 32), ("density", 80), ("steps", 30)):
        parser.add_argument("--" + name, type=int, default=default)
    parser.add_argument("--thresholds", nargs=2, type=int, default=[30, 40])
    args = parser.parse_args(argv)
    seeds = json.load(sys.stdin)
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("expected a nonempty JSON array of seeds")
    numbers = []
    for seed in seeds:
        if isinstance(seed, bool) or not isinstance(seed, (int, str)):
            raise ValueError("seed must be an integer or decimal string")
        if isinstance(seed, str) and (not seed.isascii() or not seed.isdecimal()):
            raise ValueError("seed must be a decimal string")
        number = int(seed)
        if not 0 <= number < 2**64:
            raise ValueError("seed is outside the u64 range")
        numbers.append(number)
    for number in numbers:
        record = abmseed.create_record(args.width, args.height, args.density, args.thresholds, number, args.steps)
        print(json.dumps(record, allow_nan=False))


if __name__ == "__main__":
    main()
