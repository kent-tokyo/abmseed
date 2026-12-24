#![forbid(unsafe_code)]
mod checkpoint;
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
mod rows;
mod schelling;
pub use abmseed::DirectedGraph;
pub use abmseed::Graph;
pub use abmseed::Grid;
pub use abmseed::OneAtATime;
pub use abmseed::OnlineStatistics;
pub use abmseed::ParameterGrid;
pub use abmseed::PeriodicSpace2D;
pub use abmseed::bootstrap_mean_interval;
pub use abmseed::error_metrics;
pub use abmseed::paired_bootstrap_interval;
pub use abmseed::paired_effect_size;
pub use abmseed::pearson_correlation;
pub use abmseed::quantiles;
pub use abmseed::weighted_error_metrics;
pub use abmseed::{GridSearchError, grid_search};
pub use abmseed::{Model, compare_interval, compare_models, paired_interval, sweep};
pub use abmseed::{RankingError, rank_grid};
pub use abmseed::{Schedule, Ticket};
pub use abmseed::{draw, draw_many, sample, sample_checked, sample_many};
pub use schelling::{Decision, Schelling, SchellingCheckpoint, Stats};
mod economy;
pub use economy::{Event, Exchange, ExchangeCheckpoint, Market, MarketStats, Wealth};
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

#[derive(Debug, Serialize)]
pub struct Pair {
    #[serde(serialize_with = "seed_text")]
    pub seed: u64,
    pub baseline: Stats,
    pub treatment: Stats,
    pub delta: Option<f64>,
}
fn seed_text<S: serde::Serializer>(seed: &u64, s: S) -> Result<S::Ok, S::Error> {
    s.serialize_str(&seed.to_string())
}

#[derive(Debug, Serialize)]
pub struct Comparison {
    pub pairs: Vec<Pair>,
    pub valid: usize,
    pub mean_and_ci95: Option<(f64, f64, f64)>,
    pub width: u32,
    pub height: u32,
    pub density: u8,
    pub thresholds: [u8; 2],
    pub steps: u32,
    pub version: &'static str,
}
pub fn compare(
    width: u32,
    height: u32,
    density: u8,
    thresholds: [u8; 2],
    seeds: &[u64],
    steps: u32,
) -> Result<Comparison, &'static str> {
    if seeds.is_empty() || thresholds.iter().any(|&t| t > 100) {
        return Err("invalid seeds or thresholds");
    }
    let pairs = sweep(seeds, |seed| {
        let run =
            |t| Ok::<_, &'static str>(Schelling::new(width, height, density, t, seed)?.run(steps));
        let baseline = run(thresholds[0])?;
        let treatment = run(thresholds[1])?;
        let delta = treatment
            .same_neighbor_share
            .zip(baseline.same_neighbor_share)
            .map(|(a, b)| a - b);
        Ok(Pair {
            seed,
            baseline,
            treatment,
            delta,
        })
    })
    .into_iter()
    .collect::<Result<Vec<_>, &'static str>>()?;
    let diffs: Vec<_> = pairs.iter().filter_map(|p| p.delta).collect();
    Ok(Comparison {
        pairs,
        valid: diffs.len(),
        mean_and_ci95: paired_interval(&diffs, 0),
        width,
        height,
        density,
        thresholds,
        steps,
        version: env!("CARGO_PKG_VERSION"),
    })
}
#[cfg(feature = "external-scheduler")]
pub use schelling::ScheduledTown;

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn paired() {
        let c = compare(10, 10, 80, [40, 40], &[9, u64::MAX], 20).unwrap();
        assert_eq!(c.mean_and_ci95, Some((0., 0., 0.)));
        assert!(json(&c).contains("\"18446744073709551615\""));
        assert_eq!(compare(4, 4, 0, [0, 40], &[9], 1).unwrap().valid, 0);
    }
}

mod flocking;
pub use flocking::{Boid, Flock, FlockCheckpoint, FlockConfig, FlockStats, FlockWeights};

mod experiment;
pub use experiment::{Divergence, ExperimentEnvelope, ExperimentRecord, Replay};

mod crowd;
pub use crowd::{Crowd, CrowdConfig, CrowdStats, Pedestrian, PedestrianState, Point};

mod random_walk;
pub use random_walk::{RandomWalk, WalkStats};

mod voter;
pub use voter::{Voter, VoterStats};

mod ising;
pub use ising::{Ising, IsingStats, heat_bath_up, unit_interval};

mod percolation;
pub use percolation::{Percolation, PercolationStats};

mod langton;
pub use langton::{Ant, AntStats, LangtonsAnt};

mod automaton;
pub use automaton::{CellStats, CellularAutomaton};

mod unbounded_ant;
pub use abmseed::{BoundaryCondition, Cycle, Direction, Field2D, SparseGrid, Trajectory};
pub use unbounded_ant::{UnboundedAnt, UnboundedAntStats};

mod traffic;
pub use traffic::{Traffic, TrafficStats};

mod foraging;
pub use foraging::{AntForaging, FoodSource, Forager, ForagingStats};

mod sugarscape;
pub use sugarscape::{Citizen, SugarStats, Sugarscape};

mod minority;
pub use minority::{MinorityGame, MinorityStats};

mod evolution;
pub use evolution::{EvolutionStats, EvolutionaryGame};
