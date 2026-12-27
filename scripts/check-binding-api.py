"""Check public binding names after installing the wheel and running scripts/web.sh.

The default mode fails on missing baseline exports and reports staged differences.
Use --strict on a release candidate to fail on every unaccounted difference.
This audit compares names, not parameter types or return encodings.
"""

import argparse
import inspect
import json
from pathlib import Path
import subprocess

import abmseed


BASELINE = {
    "Schelling", "Flock", "Crowd", "compare", "exchange", "market",
    "create_record", "replay_record", "create_envelope", "replay_envelope",
    "Schelling.from_cells", "Schelling.step_traced", "Schelling.first_divergence",
    "Flock.neighbors",
} | {f"{model}.{method}" for model in ("Schelling", "Flock", "Crowd")
     for method in ("step", "snapshot")}

# Shared Rust operations that could otherwise be absent on both sides.
GRAPH_API = {
    "Graph": {"remove_node", "shortest_path", "connected_components"},
    "DirectedGraph": {"remove_node", "shortest_path", "weakly_connected_components"},
}

PYTHON_ONLY = {
    "Crowd.from_data", "Schelling.snapshot_numpy", "Schelling.set_parallel", "self_check",
}
PROTOCOLS = {
    "EventQueue.__len__": "EventQueue.length",
    "OneAtATime.__next__": "OneAtATime.next_combination",
    "ParameterGrid.__next__": "ParameterGrid.next_combination",
}


def python_names():
    names = set()
    for name, obj in vars(abmseed).items():
        if name.startswith("_") or inspect.ismodule(obj):
            continue
        names.add(name)
        if inspect.isclass(obj):
            for member in dir(obj):
                key = f"{name}.{member}"
                if not member.startswith("_") or key in PROTOCOLS:
                    names.add(PROTOCOLS.get(key, key))
    return names


def missing(python, wasm):
    expected = python | wasm | BASELINE
    for graph, methods in GRAPH_API.items():
        if graph in expected:
            expected.update(f"{graph}.{method}" for method in methods)
    return {"Python": expected - python, "Wasm": expected - wasm - PYTHON_ONLY}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    script = Path(__file__).with_name("wasm-api.mjs")
    wasm = set(json.loads(subprocess.check_output(["node", script], text=True)))
    python = python_names()
    print(f"Shared names: {len(python & wasm)}")
    failed = False
    for binding, gaps in missing(python, wasm).items():
        if gaps:
            print(f"Missing in {binding}: {', '.join(sorted(gaps))}")
            failed |= args.strict or bool(gaps & BASELINE)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
