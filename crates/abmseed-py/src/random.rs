//! Reproducible draws keyed by seed, tick, agent, and stream.
use super::{m, value};
use pyo3::prelude::*;

/// Draw a reproducible 64-bit value for a seed, tick, agent, and stream.
#[pyfunction]
pub(super) fn random_draw(seed: u64, tick: u64, agent: u32, stream: u32) -> u64 {
    m::draw(seed, tick, agent, stream)
}

/// Sample uniformly from [0, bound) for a seed, tick, agent, and stream.
#[pyfunction]
pub(super) fn random_sample(
    seed: u64,
    tick: u64,
    agent: u32,
    stream: u32,
    bound: u32,
) -> PyResult<u32> {
    value(m::sample_checked(seed, tick, agent, stream, bound))
}

/// Draw one value per agent, preserving input order and duplicate IDs.
#[pyfunction]
pub(super) fn random_draws(
    py: Python<'_>,
    seed: u64,
    tick: u64,
    agents: Vec<u32>,
    stream: u32,
) -> Vec<u64> {
    py.detach(|| m::draw_many(seed, tick, &agents, stream))
}

/// Sample one bounded value per agent, preserving input order and duplicate IDs.
#[pyfunction]
pub(super) fn random_samples(
    py: Python<'_>,
    seed: u64,
    tick: u64,
    agents: Vec<u32>,
    stream: u32,
    bound: u32,
) -> PyResult<Vec<u32>> {
    value(py.detach(|| m::sample_many(seed, tick, &agents, stream, bound)))
}
