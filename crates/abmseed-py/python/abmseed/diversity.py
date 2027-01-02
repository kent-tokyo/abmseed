"""Diversity and compositional dissimilarity for nonnegative abundances.

Category positions must be aligned when comparing two vectors. These are
summary statistics, not tests of significance or evidence of causality. The
calculations are the Rust module ``abmseed::diversity``.
"""
from __future__ import annotations

from . import abmseed as _native
from ._numeric import _float, _floats


def richness(values: list[float]) -> int:
    return _native._richness(_floats(values))


def relative_abundances(values: list[float]) -> list[float | None] | None:
    return _native._relative_abundances(_floats(values))


def shannon_entropy(values: list[float]) -> float | None:
    return _native._diversity('shannon_entropy', _floats(values))


def shannon_effective(values: list[float]) -> float | None:
    return _native._diversity('shannon_effective', _floats(values))


def pielou_evenness(values: list[float]) -> float | None:
    return _native._diversity('pielou_evenness', _floats(values))


def simpson_concentration(values: list[float]) -> float | None:
    return _native._diversity('simpson_concentration', _floats(values))


def gini_simpson(values: list[float]) -> float | None:
    return _native._diversity('gini_simpson', _floats(values))


def inverse_simpson(values: list[float]) -> float | None:
    return _native._diversity('inverse_simpson', _floats(values))


def berger_parker(values: list[float]) -> float | None:
    return _native._diversity('berger_parker', _floats(values))


def inverse_berger_parker(values: list[float]) -> float | None:
    return _native._diversity('inverse_berger_parker', _floats(values))


def hill_number(values: list[float], order: float) -> float | None:
    return _native._diversity('hill_number', _floats(values), _float(order))


def renyi_entropy(values: list[float], order: float) -> float | None:
    return _native._diversity('renyi_entropy', _floats(values), _float(order))


def tsallis_entropy(values: list[float], order: float) -> float | None:
    return _native._diversity('tsallis_entropy', _floats(values), _float(order))


def margalef_index(values: list[int]) -> float | None:
    return _native._diversity('margalef_index', _floats(values))


def menhinick_index(values: list[int]) -> float | None:
    return _native._diversity('menhinick_index', _floats(values))


def unbiased_gini_simpson(values: list[int]) -> float | None:
    return _native._diversity('unbiased_gini_simpson', _floats(values))


def miller_madow_entropy(values: list[int]) -> float | None:
    return _native._diversity('miller_madow_entropy', _floats(values))


def chao1(values: list[int]) -> float | None:
    return _native._diversity('chao1', _floats(values))


def shared_richness(left: list[float], right: list[float]) -> int:
    return _native._shared_richness(_floats(left), _floats(right))


def jaccard_similarity(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('jaccard_similarity', _floats(left), _floats(right))


def sorensen_similarity(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('sorensen_similarity', _floats(left), _floats(right))


def bray_curtis(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('bray_curtis', _floats(left), _floats(right))


def hellinger_distance(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('hellinger_distance', _floats(left), _floats(right))


def jensen_shannon_divergence(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('jensen_shannon_divergence', _floats(left), _floats(right))


def jensen_shannon_distance(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('jensen_shannon_distance', _floats(left), _floats(right))


def kullback_leibler(left: list[float], right: list[float]) -> float | None:
    """Directional KL(left || right); infinite values are returned as None."""
    return _native._dissimilarity('kullback_leibler', _floats(left), _floats(right))


def overlap_coefficient(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('overlap_coefficient', _floats(left), _floats(right))


def cosine_similarity(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('cosine_similarity', _floats(left), _floats(right))


def aitchison_distance(left: list[float], right: list[float]) -> float | None:
    return _native._dissimilarity('aitchison_distance', _floats(left), _floats(right))
