"""Array operations for models written in Python (requires NumPy).

Keep agent state in NumPy arrays and hand whole arrays to Rust instead of
looping in Python. Arrays of the expected dtype are read without copying.
Random draws are the same as :func:`abmseed.random_draw`, so a model built
from these operations can reproduce a built-in model exactly.

A synchronous Schelling step::

    same, occupied = bulk.neighbor_counts(grid)
    cells = grid.ravel()                      # a view: moves update `grid`
    unhappy = 100 * same.astype(np.int16) < threshold * occupied.astype(np.int16)
    ids = np.flatnonzero(unhappy.ravel()[positions])
    vacant = np.flatnonzero(cells == 0)
    targets = np.full(len(positions), -1)
    targets[ids] = vacant[bulk.samples(seed, tick, ids, 2, len(vacant))]
    priorities = np.zeros(len(positions), np.uint64)
    priorities[ids] = bulk.draws(seed, tick, ids, 3)
    bulk.move(cells, positions, targets, bulk.resolve(targets, priorities))
"""
from __future__ import annotations

from typing import Any

import numpy as np

from . import abmseed as _native

__all__ = [
    "AgentSet", "count_neighbors", "draws", "move", "neighbor_counts", "radius_neighbors",
    "resolve", "samples", "transition", "weighted_samples",
]


def _integers(values: Any, dtype: type, label: str) -> np.ndarray:
    """A contiguous 1D array of ``dtype``; refuses to truncate or wrap."""
    array = np.asarray(values)
    if array.ndim != 1 or (array.size and array.dtype.kind not in "iu"):
        raise ValueError(f"{label} must be a one-dimensional integer array")
    if array.size and array.dtype != dtype:
        info = np.iinfo(dtype)
        if int(array.min()) < info.min or int(array.max()) > info.max:
            raise ValueError(f"{label} is out of range for {info.dtype}")
    return np.ascontiguousarray(array, dtype=dtype)


def _count(value: Any, start: int = 0) -> int:
    """A number of agents whose IDs, from ``start``, stay below 2**32."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError("count must be a non-negative integer")
    if not 0 <= value <= 2**32 - start:
        raise ValueError("count must be non-negative and keep agent IDs below 2**32")
    return int(value)


def _convert(value: Any, dtype: np.dtype, label: str) -> np.ndarray:
    """``value`` as ``dtype``; refuses to truncate, wrap or cut off values.

    Rounding between floating point types is allowed, but not overflow.
    """
    array = np.asarray(value)
    if array.dtype == dtype or dtype == object:
        return array.astype(dtype)
    source, target = array.dtype.kind, dtype.kind
    numbers = "biufc"
    exact = True
    if target in numbers and source in numbers:
        if source == "c" and target != "c":
            exact = False
        else:
            with np.errstate(all="ignore"):
                out = array.astype(dtype, casting="unsafe")
                if target in "fc" and source in "fc":
                    exact = bool(np.all(np.isfinite(out) | ~np.isfinite(array)))
                else:
                    exact = bool(np.all(out.astype(array.dtype) == array))
                    if source in "iu" and target in "iu":
                        exact = exact and bool(np.all((out < 0) == (array < 0)))
    elif (source in numbers) != (target in numbers):
        exact = False
    else:
        try:
            out = array.astype(dtype, casting="same_kind")
        except TypeError:
            exact = False
        else:
            exact = bool(np.all(out == array))
    if not array.size:
        return np.empty(array.shape, dtype)
    if not exact:
        raise ValueError(f"{label}: {array.dtype} values do not fit in {dtype} without changing")
    return out


def _grid(grid: Any) -> np.ndarray:
    array = np.asarray(grid)
    if array.ndim != 2 or array.dtype not in (np.uint8, np.bool_):
        raise ValueError("grid must be a two-dimensional uint8 or bool array")
    return np.ascontiguousarray(array, dtype=np.uint8)


def _periodic(boundary: str) -> bool:
    if boundary not in ("periodic", "open"):
        raise ValueError("boundary must be 'periodic' or 'open'")
    return boundary == "periodic"


def _moore(neighborhood: str) -> bool:
    if neighborhood not in ("moore", "von_neumann"):
        raise ValueError("neighborhood must be 'moore' or 'von_neumann'")
    return neighborhood == "moore"


def neighbor_counts(grid: Any, *, boundary: str = "periodic",
                    neighborhood: str = "moore") -> tuple[np.ndarray, np.ndarray]:
    """``(same, occupied)`` for every cell of a grid where 0 means empty.

    ``occupied`` counts non-empty neighbors and ``same`` those holding the
    cell's own value (0 for empty cells). Both have the grid's shape.
    """
    return _native._bulk_neighbor_counts(_grid(grid), _periodic(boundary), _moore(neighborhood))


def count_neighbors(grid: Any, state: int | None = None, *, boundary: str = "periodic",
                    neighborhood: str = "moore") -> np.ndarray:
    """Neighbors of every cell equal to ``state``, or non-zero if ``state`` is None."""
    return _native._bulk_count_neighbors(
        _grid(grid), state, _periodic(boundary), _moore(neighborhood))


def draws(seed: int, tick: int, ids: Any, stream: int) -> np.ndarray:
    """A reproducible uint64 for each agent ID."""
    return _native._bulk_draws(seed, tick, _integers(ids, np.int64, "ids"), stream)


def samples(seed: int, tick: int, ids: Any, stream: int, bound: int) -> np.ndarray:
    """A reproducible uniform integer in ``[0, bound)`` for each agent ID."""
    return _native._bulk_samples(seed, tick, _integers(ids, np.int64, "ids"), stream, bound)


def resolve(targets: Any, priorities: Any) -> np.ndarray:
    """Pick one winner for every contested target.

    ``targets[i]`` is where agent ``i`` wants to go, or negative to stay.
    The highest priority wins and ties go to the lowest index. Returns a
    boolean array that is True for the winners.
    """
    return _native._bulk_resolve(_integers(targets, np.int64, "targets"),
                                 _integers(priorities, np.uint64, "priorities"))


def move(cells: np.ndarray, positions: np.ndarray, targets: Any, winners: Any) -> int:
    """Move the winners in place and return how many moved.

    ``cells`` (uint8, one-dimensional, such as ``grid.ravel()`` of a contiguous
    grid) and ``positions`` (int64) are updated. Every agent, moving or not,
    must be on its own occupied cell, and every winner must go to a distinct
    cell that was empty before the call (a cell that another agent leaves in
    the same call does not count). Otherwise nothing changes and ``ValueError``
    is raised, so the result does not depend on the order of the agents.
    """
    for array, dtype, label in ((cells, np.uint8, "cells"), (positions, np.int64, "positions")):
        if not (isinstance(array, np.ndarray) and array.dtype == dtype and array.ndim == 1
                and array.flags.c_contiguous and array.flags.writeable):
            raise ValueError(f"{label} must be a writable contiguous 1D {dtype.__name__} array")
    mask = np.asarray(winners)
    if mask.ndim != 1 or mask.dtype != np.bool_:
        raise ValueError("winners must be a one-dimensional boolean array")
    return _native._bulk_move(cells, positions, _integers(targets, np.int64, "targets"),
                              np.ascontiguousarray(mask))


def _floats(values: Any, ndim: int, label: str) -> np.ndarray:
    array = np.asarray(values)
    if array.ndim != ndim or (array.size and array.dtype.kind not in "iuf"):
        raise ValueError(f"{label} must be a {ndim}-dimensional array of real numbers")
    return np.ascontiguousarray(array, dtype=np.float64)


def radius_neighbors(points: Any, radius: float, *,
                     size: tuple[float, float] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """``(offsets, indices)`` of the points within ``radius`` of each point.

    ``points`` has shape ``(n, 2)``. The neighbors of point ``i`` are
    ``indices[offsets[i]:offsets[i + 1]]``, ascending, without ``i`` itself.
    Distances equal to the radius count. With ``size=(width, height)`` the
    plane wraps around, and each side must be at least twice the radius.
    """
    points = _floats(points, 2, "points")
    period = None if size is None else (float(size[0]), float(size[1]))
    return _native._bulk_radius_neighbors(points, float(radius), period)


def weighted_samples(seed: int, tick: int, ids: Any, stream: int, weights: Any) -> np.ndarray:
    """A reproducible index into ``weights`` for each agent ID, drawn in
    proportion to the weights."""
    return _native._bulk_weighted_samples(
        _floats(weights, 1, "weights"), seed, tick, _integers(ids, np.int64, "ids"), stream)


def transition(states: Any, matrix: Any, seed: int, tick: int, ids: Any,
               stream: int) -> np.ndarray:
    """The next state of each agent of a Markov chain.

    Row ``states[i]`` of the square ``matrix`` holds the probabilities of the
    next state of agent ``i`` and must sum to 1.
    """
    return _native._bulk_transition(
        _integers(states, np.int64, "states"), _floats(matrix, 2, "matrix"), seed, tick,
        _integers(ids, np.int64, "ids"), stream)


class AgentSet:
    """Agents stored as one NumPy array per attribute, with stable IDs.

    IDs increase from 0 and are never reused; agents stay in ID order, so
    ``ids`` can be passed to :func:`draws` and :func:`samples`::

        agents = AgentSet(100, wealth=10, age=np.arange(100))
        agents["wealth"] += 1
        agents.remove(agents["age"] > 90)
        agents.add(5, wealth=0, age=0)
    """

    def __init__(self, count: int = 0, **columns: Any):
        count = _count(count)
        self._ids = np.arange(count, dtype=np.int64)
        self._next = count
        self._columns = {name: self._column(value, count) for name, value in columns.items()}

    @staticmethod
    def _column(value: Any, count: int) -> np.ndarray:
        array = np.asarray(value)
        return np.array(np.broadcast_to(array, (count, *array.shape[1:])))

    @property
    def ids(self) -> np.ndarray:
        """Read-only IDs, ascending."""
        view = self._ids.view()
        view.flags.writeable = False
        return view

    @property
    def names(self) -> list[str]:
        return list(self._columns)

    def __len__(self) -> int:
        return len(self._ids)

    def __getitem__(self, name: str) -> np.ndarray:
        """The attribute array itself; writing to it changes the agents."""
        return self._columns[name]

    def __setitem__(self, name: str, value: Any) -> None:
        """Set every agent's value (a scalar is repeated), adding the column if new.

        An existing column keeps its dtype, and values that would change on
        conversion raise ``ValueError``.
        """
        old = self._columns.get(name)
        if old is None:
            self._columns[name] = self._column(value, len(self))
        elif old is not value:
            old[...] = np.broadcast_to(_convert(value, old.dtype, name), old.shape)

    def add(self, count: int, **columns: Any) -> np.ndarray:
        """Append ``count`` agents, giving a value for every column; returns their IDs."""
        if set(columns) != set(self._columns):
            raise ValueError(f"give exactly these columns: {sorted(self._columns)}")
        count = _count(count, self._next)
        added = {}
        for name, value in columns.items():
            old = self._columns[name]
            new = np.broadcast_to(_convert(value, old.dtype, name), (count, *old.shape[1:]))
            added[name] = np.concatenate([old, new])
        ids = np.arange(self._next, self._next + count, dtype=np.int64)
        self._columns = added
        self._ids = np.concatenate([self._ids, ids])
        self._next += count
        return ids

    def remove(self, mask: Any) -> int:
        """Drop the agents where ``mask`` is True; returns how many."""
        mask = np.asarray(mask)
        if mask.dtype != np.bool_ or mask.shape != self._ids.shape:
            raise ValueError("mask must be a boolean array with one value per agent")
        keep = ~mask
        self._ids = self._ids[keep]
        self._columns = {name: column[keep] for name, column in self._columns.items()}
        return int(np.count_nonzero(mask))
