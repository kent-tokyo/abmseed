#![forbid(unsafe_code)]

/// Largest grid (cells) or population the built-in models accept: 2^26, an
/// 8192 x 8192 grid. The WebAssembly bindings keep the lower limit
/// [`WASM_MAX_CELLS`] because browsers cap the memory of one module.
pub const MAX_CELLS: u32 = 1 << 26;
/// Limit used by the WebAssembly bindings: 2^22, a 2048 x 2048 grid.
pub const WASM_MAX_CELLS: u32 = 1 << 22;
/// With the `parallel` feature, steps of at least this many cells or agents
/// run on the rayon thread pool. Results do not depend on it: every agent's
/// random draw is keyed by seed, tick and id, never by thread or order.
#[cfg(feature = "parallel")]
pub(crate) const PARALLEL_MIN: usize = 65_536;

mod auction;
mod automaton;
mod cascade;
mod checkpoint;
mod comparison;
mod confidence;
mod crowd;
mod culture;
mod dilemma;
mod economy;
mod epidemic;
mod evolution;
mod experiment;
mod flocking;
mod foraging;
mod herding;
mod ising;
mod langton;
mod minority;
mod percolation;
mod preferential;
mod random_walk;
mod rows;
mod sandpile;
mod schelling;
mod sugarscape;
mod traffic;
mod unbounded_ant;
mod voter;

pub use abmseed_core::{
    BoundaryCondition, Cycle, DirectedGraph, Direction, Field2D, Graph, Grid, GridSearchError,
    Model, OneAtATime, OnlineStatistics, ParameterGrid, PeriodicSpace2D, RankingError, Schedule,
    SparseGrid, TInterval, Ticket, Trajectory, bootstrap_mean_interval, compare_interval,
    compare_models, draw, draw_many, error_metrics, grid_search, mean_t_interval,
    paired_bootstrap_interval, paired_effect_size, paired_interval, paired_t_interval,
    pearson_correlation, quantiles, rank_grid, sample, sample_checked, sample_many, sweep,
    weighted_error_metrics,
};
pub use auction::{AuctionStats, DoubleAuction};
pub use automaton::{CellStats, CellularAutomaton};
pub use cascade::{CascadeStats, ThresholdCascade};
pub use comparison::{Comparison, Pair, compare};
pub use confidence::{BoundedConfidence, ConfidenceStats, OPINION_SCALE};
pub use crowd::{Crowd, CrowdConfig, CrowdStats, Pedestrian, PedestrianState, Point};
pub use culture::{CulturalDissemination, CultureStats};
pub use dilemma::{DilemmaStats, SpatialDilemma};
pub use economy::{Event, Exchange, ExchangeCheckpoint, Market, MarketStats, Wealth};
pub use epidemic::{Epidemic, EpidemicStats};
pub use evolution::{EvolutionStats, EvolutionaryGame};
pub use experiment::{Divergence, ExperimentEnvelope, ExperimentRecord, Replay};
pub use flocking::{Boid, Flock, FlockCheckpoint, FlockConfig, FlockStats, FlockWeights};
pub use foraging::{AntForaging, FoodSource, Forager, ForagingStats};
pub use herding::{Herding, HerdingStats};
pub use ising::{Ising, IsingStats, heat_bath_up, unit_interval};
pub use langton::{Ant, AntStats, LangtonsAnt};
pub use minority::{MinorityGame, MinorityStats};
pub use percolation::{Percolation, PercolationStats};
pub use preferential::{AttachmentStats, PreferentialAttachment};
pub use random_walk::{RandomWalk, WalkStats};
pub use sandpile::{Sandpile, SandpileStats};
#[cfg(feature = "external-scheduler")]
pub use schelling::ScheduledTown;
pub use schelling::{Decision, Schelling, SchellingCheckpoint, Stats};
pub use sugarscape::{Citizen, SugarStats, Sugarscape};
pub use traffic::{Traffic, TrafficStats};
pub use unbounded_ant::{UnboundedAnt, UnboundedAntStats};
pub use voter::{Voter, VoterStats};

use serde::Serialize;

pub fn json<T: Serialize>(v: &T) -> String {
    serde_json::to_string(v).expect("built-in values serialize")
}

/// Advance a model and serialize every observation in step order.
pub fn observed_json<M: Model>(model: &mut M, steps: u32) -> String
where
    M::Output: Serialize,
{
    let mut observations = Vec::new();
    model.run_observed(steps, |_, observation| observations.push(observation));
    json(&observations)
}

/// Advance a model and serialize observations at the requested interval.
pub fn sampled_json<M: Model>(
    model: &mut M,
    steps: u32,
    interval: u32,
) -> Result<String, &'static str>
where
    M::Output: Serialize,
{
    let mut observations = Vec::new();
    model.run_sampled(steps, interval, |step, observation| {
        observations.push((step, observation))
    })?;
    Ok(json(&observations))
}
