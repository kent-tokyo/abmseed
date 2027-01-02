//! Use bigint for seeds, Uint8Array for grids, BigUint64Array for seed lists.
#![forbid(unsafe_code)]

use abmseed_models as m;
use serde::de::DeserializeOwned;
use wasm_bindgen::prelude::*;

mod random;
pub use random::{random_draw, random_draws, random_sample, random_samples};
mod schelling;
pub use schelling::{Schelling, compare};
mod flock;
pub use flock::Flock;

mod statistics;
pub use statistics::{
    OnlineStatistics, error_metrics, mean_t_interval, paired_bootstrap, paired_effect_size,
    paired_t_interval, pearson_correlation, quantiles, weighted_error_metrics,
};

/// Lazily enumerate numeric parameter axes supplied as a JSON array of arrays.
#[wasm_bindgen]
pub struct ParameterGrid(m::ParameterGrid<f64>);
#[wasm_bindgen]
impl ParameterGrid {
    #[wasm_bindgen(constructor)]
    pub fn new(axes_json: &str) -> Result<ParameterGrid, String> {
        Ok(Self(m::ParameterGrid::new(parse_json(axes_json)?)))
    }
    /// Return a combination as a Float64Array, or undefined when exhausted.
    #[wasm_bindgen(js_name = next_combination)]
    pub fn next_combination(&mut self) -> Option<Vec<f64>> {
        self.0.next()
    }
}

mod parameters;
pub use parameters::{OneAtATime, grid_search, rank_grid};

mod events;
pub use events::EventQueue;

mod spatial;
pub use spatial::{DirectedGraph, Graph, PeriodicGrid, PeriodicSpace2D};

/// Browsers cap the memory of one module, so the bindings keep the lower
/// limit of 2^22 cells or agents (native Rust and Python accept 2^26).
pub(crate) fn fits(count: u64) -> Result<(), String> {
    if count > u64::from(m::WASM_MAX_CELLS) {
        return Err(format!(
            "at most {} cells or agents in WebAssembly",
            m::WASM_MAX_CELLS
        ));
    }
    Ok(())
}
/// `fits` for a `width` by `height` grid.
pub(crate) fn fits_grid(width: u32, height: u32) -> Result<(), String> {
    fits(u64::from(width) * u64::from(height))
}
pub(crate) fn parse_json<T: DeserializeOwned>(json: &str) -> Result<T, String> {
    serde_json::from_str(json).map_err(|error| error.to_string())
}
fn pct(n: u32) -> Result<u8, String> {
    if n > 100 {
        return Err("grid or percentage out of range".into());
    }
    Ok(n as u8)
}
mod economy;
pub use economy::{Exchange, Market, exchange, market};

mod records;
pub use records::{create_envelope, create_record, replay_envelope, replay_record};

#[cfg(feature = "demo")]
mod demo;

mod crowd;
pub use crowd::Crowd;

mod analytic;
pub use analytic::{
    AntForaging, BoundedConfidence, CellularAutomaton, CulturalDissemination, DoubleAuction,
    Epidemic, EvolutionaryGame, Herding, Ising, LangtonsAnt, MinorityGame, Percolation,
    PreferentialAttachment, RandomWalk, Sandpile, SpatialDilemma, Sugarscape, ThresholdCascade,
    Traffic, UnboundedAnt, Voter,
};
