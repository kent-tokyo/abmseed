"""Execute Jupyter notebooks top to bottom and fail on the first error.

Usage: python scripts/run-notebooks.py examples/tutorials/*.ipynb

Each notebook runs in its own directory with a fresh kernel. Notebooks must be
committed without outputs so that diffs stay readable; pass --allow-outputs to
skip that check.
"""
import argparse
import os
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("notebooks", nargs="+", type=Path)
    parser.add_argument("--timeout", type=int, default=600, help="seconds per cell")
    parser.add_argument("--allow-outputs", action="store_true")
    args = parser.parse_args()
    os.environ.setdefault("MPLBACKEND", "Agg")
    failed = []
    for path in args.notebooks:
        book = nbformat.read(path, as_version=4)
        stored = [i for i, c in enumerate(book.cells)
                  if c.cell_type == "code" and (c.outputs or c.execution_count)]
        if stored and not args.allow_outputs:
            print(f"{path}: clear outputs before committing (cells {stored})", file=sys.stderr)
            failed.append(path)
            continue
        start = time.perf_counter()
        client = NotebookClient(book, timeout=args.timeout, kernel_name="python3",
                                resources={"metadata": {"path": str(path.parent)}})
        try:
            client.execute()
        except Exception as error:  # nbclient raises CellExecutionError with the traceback
            print(f"{path}: FAILED\n{error}", file=sys.stderr)
            failed.append(path)
            continue
        print(f"{path}: ok in {time.perf_counter() - start:.1f} s")
    if failed:
        sys.exit(f"{len(failed)} notebook(s) failed")


if __name__ == "__main__":
    main()
