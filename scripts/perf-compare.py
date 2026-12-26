#!/usr/bin/env python3
"""Compare the time of large models in this tree with earlier revisions.

Usage: scripts/perf-compare.py [--runs 7] [--threads 4] REF...

Builds the `scale` example here and in a temporary worktree of each REF, runs
them in turn so that drift on a shared machine affects all alike, and prints a
Markdown table of median milliseconds. Timings are a record, not a pass/fail gate.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
CASES = [("random-walk", 4096), ("exchange", 2048), ("exchange", 4096), ("schelling", 1024)]
STEPS = 3


def build(tree, target):
    subprocess.run(
        ["cargo", "build", "-q", "--release", "--locked", "-p", "abmseed-models",
         "--features", "parallel", "--example", "scale"],
        cwd=tree, env={**os.environ, "CARGO_TARGET_DIR": str(target)}, check=True,
    )
    name = "scale.exe" if os.name == "nt" else "scale"
    return target / "release" / "examples" / name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("refs", nargs="+")
    parser.add_argument("--runs", type=int, default=7)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    env = {**os.environ, "RAYON_NUM_THREADS": str(args.threads)}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        binaries = {}
        for number, ref in enumerate(args.refs):
            tree = tmp / f"tree{number}"
            subprocess.run(["git", "worktree", "add", "-q", "--detach", str(tree), ref],
                           cwd=ROOT, check=True)
            try:
                binaries[ref] = build(tree, tmp / "target-base")
                saved = tmp / f"scale{number}"
                shutil.copy2(binaries[ref], saved)
                binaries[ref] = saved
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", str(tree)],
                               cwd=ROOT, check=True)
        binaries["this tree"] = build(ROOT, ROOT / "target")

        print(f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs, "
              f"{args.threads} threads, median of {args.runs} runs, milliseconds\n")
        print("| model | side | revision | build | one step | build + "
              f"{STEPS} steps |")
        print("| --- | ---: | --- | ---: | ---: | ---: |")
        for model, side in CASES:
            samples = {name: [] for name in binaries}
            for _ in range(args.runs):
                for name, binary in binaries.items():
                    out = subprocess.run(
                        [str(binary), model, str(side), str(STEPS)],
                        env=env, check=True, capture_output=True, text=True,
                    ).stdout
                    row = json.loads(out)
                    build_ms, step_ms = 1000 * row["build_s"], 1000 * row["step_s"]
                    samples[name].append((build_ms, step_ms, build_ms + STEPS * step_ms))
            for name, rows in samples.items():
                medians = " | ".join(f"{statistics.median(c):.2f}" for c in zip(*rows))
                print(f"| {model} | {side} | {name} | {medians} |")


if __name__ == "__main__":
    main()
