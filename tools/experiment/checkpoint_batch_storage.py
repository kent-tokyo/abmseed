"""Atomically save and resume multi-seed checkpoint batches.

One writer should own a file at a time. Saving a completed chunk atomically
replaces the previous file; directory metadata is not fsynced.
"""
from .storage import write_atomic

import json
from . import checkpoint_batch
from .digest import load_json


def load(path):
    with open(path, encoding="utf-8") as source:
        batch = load_json(source)
    checkpoint_batch.inspect(batch)
    return batch


def save(path, batch, *, overwrite=False):
    if type(overwrite) is not bool:
        raise ValueError("overwrite must be a boolean")
    checkpoint_batch.inspect(batch)
    data = json.dumps(batch, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"
    write_atomic(path, data, overwrite=overwrite, prefix=".abmseed-batch-")


def resume(path, target, interval):
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (target, interval)):
        raise ValueError("target and interval must be integers")
    if not 0 <= target <= 2**64 - 1 or not 1 <= interval <= 2**32 - 1:
        raise ValueError("target or interval out of range")
    batch = load(path)
    tick = int(checkpoint_batch.inspect(batch)["tick"])
    if target < tick:
        raise ValueError("target precedes batch")
    while tick < target:
        batch = checkpoint_batch.advance(batch, min(interval, target - tick))
        save(path, batch, overwrite=True)
        tick = int(batch["payload"]["tick"])
    return checkpoint_batch.summarize(batch)
