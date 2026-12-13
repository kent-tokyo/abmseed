"""Repeated binary games. False means cooperation and True means defection."""
from typing import NamedTuple, Sequence
from . import abmseed as _native

Matrix = Sequence[Sequence[int]]
PRISONERS_DILEMMA, CHICKEN, STAG_HUNT, MATCHING_PENNIES = (
    tuple(map(tuple, rows)) for rows in
    (_native._PD, _native._CHICKEN, _native._STAG, _native._PENNIES)
)


class Round(NamedTuple):
    intended: tuple[bool, bool]
    played: tuple[bool, bool]
    scores: tuple[int, int]


def play(left: str, right: str, rounds: int, *, matrix: Matrix = PRISONERS_DILEMMA,
         seed: int = 0, noise: float = 0.0) -> list[Round]:
    """Return the full match, including independent execution errors."""
    return [Round(tuple(a), tuple(b), tuple(c))
            for a, b, c in _native._play(matrix, [left, right], rounds, seed, noise)]


def tournament(players: Sequence[str], rounds: int, *, matrix: Matrix = PRISONERS_DILEMMA,
               seed: int = 0, noise: float = 0.0) -> list[tuple[int, str, int]]:
    """Return (entry index, strategy, total payoff) in descending score order."""
    entries = list(players)
    totals = _native._tournament(matrix, entries, rounds, seed, noise)
    return [(i, entries[i], totals[i]) for i in sorted(range(len(entries)), key=lambda i: -totals[i])]


def first_difference(a: Sequence[Round], b: Sequence[Round], *, intended: bool = False
                     ) -> tuple[int, tuple[int, ...]] | None:
    """Compare the common prefix. Return zero-based round and all differing seats."""
    for tick, (left, right) in enumerate(zip(a, b)):
        x, y = (left.intended, right.intended) if intended else (left.played, right.played)
        if x != y:
            return tick, tuple(i for i in range(2) if x[i] != y[i])
    return None
