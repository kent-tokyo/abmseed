//! Reproducible draws keyed by seed, tick, agent, and stream.
use super::m;
use wasm_bindgen::prelude::*;

/// Draw a reproducible 64-bit value for a seed, tick, agent, and stream.
#[wasm_bindgen]
pub fn random_draw(seed: u64, tick: u64, agent: u32, stream: u32) -> u64 {
    m::draw(seed, tick, agent, stream)
}

/// Sample uniformly from [0, bound) using a reproducible key.
#[wasm_bindgen]
pub fn random_sample(
    seed: u64,
    tick: u64,
    agent: u32,
    stream: u32,
    bound: u32,
) -> Result<u32, String> {
    m::sample_checked(seed, tick, agent, stream, bound).map_err(String::from)
}

/// Draw one value per agent in input order.
#[wasm_bindgen]
pub fn random_draws(seed: u64, tick: u64, agents: Vec<u32>, stream: u32) -> Vec<u64> {
    m::draw_many(seed, tick, &agents, stream)
}

/// Sample one bounded value per agent in input order.
#[wasm_bindgen]
pub fn random_samples(
    seed: u64,
    tick: u64,
    agents: Vec<u32>,
    stream: u32,
    bound: u32,
) -> Result<Vec<u32>, String> {
    m::sample_many(seed, tick, &agents, stream, bound).map_err(String::from)
}
