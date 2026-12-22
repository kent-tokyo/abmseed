//! Use bigint for seeds, Uint8Array for grids, BigUint64Array for seed lists.
use abmseed_models as m;
use m::Model;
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

mod statistics;
pub use statistics::{
    OnlineStatistics, error_metrics, paired_bootstrap, paired_effect_size, pearson_correlation,
    quantiles, weighted_error_metrics,
};

/// Lazily enumerate numeric parameter axes supplied as a JSON array of arrays.
#[wasm_bindgen]
pub struct ParameterGrid(m::ParameterGrid<f64>);
#[wasm_bindgen]
impl ParameterGrid {
    #[wasm_bindgen(constructor)]
    pub fn new(axes_json: &str) -> Result<ParameterGrid, String> {
        let axes: Vec<Vec<f64>> =
            serde_json::from_str(axes_json).map_err(|error| error.to_string())?;
        Ok(Self(m::ParameterGrid::new(axes)))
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

#[wasm_bindgen]
pub struct Schelling(m::Schelling);

#[wasm_bindgen]
impl Schelling {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        density: u32,
        threshold: u32,
        seed: u64,
    ) -> Result<Self, String> {
        fits(u64::from(width) * u64::from(height))?;
        Ok(Self(m::Schelling::new(
            width,
            height,
            pct(density)?,
            pct(threshold)?,
            seed,
        )?))
    }
    pub fn from_cells(
        width: u32,
        height: u32,
        cells: Vec<u8>,
        threshold: u32,
        seed: u64,
    ) -> Result<Self, String> {
        fits(u64::from(width) * u64::from(height))?;
        Ok(Self(m::Schelling::from_cells(
            width,
            height,
            cells,
            pct(threshold)?,
            seed,
        )?))
    }
    pub fn step(&mut self, steps: u32) -> String {
        m::json(&self.0.run(steps))
    }
    /// JSON statistics after each completed step.
    pub fn step_series(&mut self, steps: u32) -> String {
        m::observed_json(&mut self.0, steps)
    }

    /// Return JSON pairs of relative step and statistics at each interval.
    pub fn step_sampled(&mut self, steps: u32, interval: u32) -> Result<String, String> {
        m::sampled_json(&mut self.0, steps, interval).map_err(String::from)
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
    /// Row-major cell index for each stable agent ID.
    pub fn agent_positions(&self) -> Vec<u32> {
        self.0.agent_positions().to_vec()
    }
    /// Serialize the current simulation state as JSON.
    pub fn checkpoint(&self) -> String {
        m::json(&self.0.checkpoint())
    }
    /// Restore a simulation from a checkpoint created by the same version.
    pub fn from_checkpoint(checkpoint: &str) -> Result<Schelling, String> {
        let checkpoint: m::SchellingCheckpoint =
            serde_json::from_str(checkpoint).map_err(|error| error.to_string())?;
        fits(u64::from(checkpoint.width) * u64::from(checkpoint.height))?;
        Ok(Self(m::Schelling::from_checkpoint(checkpoint)?))
    }
    pub fn step_traced(&mut self) -> String {
        m::json(&self.0.step_traced())
    }
    pub fn first_divergence(&self, other_threshold: u32, steps: u32) -> Result<String, String> {
        Ok(m::json(
            &self.0.first_divergence(pct(other_threshold)?, steps)?,
        ))
    }
}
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
fn pct(n: u32) -> Result<u8, String> {
    if n > 100 {
        return Err("grid or percentage out of range".into());
    }
    Ok(n as u8)
}
#[wasm_bindgen]
pub fn compare(
    width: u32,
    height: u32,
    density: u32,
    thresholds: Box<[u8]>,
    seeds: Box<[u64]>,
    steps: u32,
) -> Result<String, String> {
    let thresholds = thresholds
        .into_vec()
        .try_into()
        .map_err(|_| "expected two thresholds")?;
    Ok(m::json(&m::compare(
        width,
        height,
        pct(density)?,
        thresholds,
        &seeds,
        steps,
    )?))
}
mod economy;
pub use economy::{Exchange, Market, exchange, market};

#[wasm_bindgen]
pub struct Flock(m::Flock);
#[wasm_bindgen]
impl Flock {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: f64,
        height: f64,
        radius: f64,
        separation: f64,
        speed: f64,
        dt: f64,
        boids: Vec<f64>,
    ) -> Result<Self, String> {
        if !boids.len().is_multiple_of(4) {
            return Err("boids require x,y,vx,vy".into());
        }
        let config = m::FlockConfig {
            width,
            height,
            radius,
            separation,
            speed,
            dt,
        };
        let boids = boids
            .as_chunks::<4>()
            .0
            .iter()
            .map(|b| m::Boid {
                x: b[0],
                y: b[1],
                vx: b[2],
                vy: b[3],
            })
            .collect();
        Ok(Self(m::Flock::new(config, boids)?))
    }
    pub fn step(&mut self, steps: u32) -> String {
        m::json(&self.0.run(steps))
    }
    /// JSON statistics after each completed step.
    pub fn step_series(&mut self, steps: u32) -> String {
        m::observed_json(&mut self.0, steps)
    }

    /// Return JSON pairs of relative step and statistics at each interval.
    pub fn step_sampled(&mut self, steps: u32, interval: u32) -> Result<String, String> {
        m::sampled_json(&mut self.0, steps, interval).map_err(String::from)
    }
    pub fn snapshot(&self) -> String {
        m::json(&self.0.snapshot())
    }
    /// Serialize the current flock state as JSON.
    pub fn checkpoint(&self) -> String {
        m::json(&self.0.checkpoint())
    }
    /// Restore a checkpoint created by the same engine version.
    pub fn from_checkpoint(checkpoint: &str) -> Result<Flock, String> {
        let checkpoint: m::FlockCheckpoint =
            serde_json::from_str(checkpoint).map_err(|error| error.to_string())?;
        Ok(Self(m::Flock::from_checkpoint(checkpoint)?))
    }
    /// Change the cohesion, alignment and separation weights.
    pub fn set_weights(
        &mut self,
        cohesion: f64,
        alignment: f64,
        separation: f64,
    ) -> Result<(), String> {
        Ok(self.0.set_weights(m::FlockWeights {
            cohesion,
            alignment,
            separation,
        })?)
    }
    pub fn neighbors(&self, id: usize) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .neighbors(id)
            .ok_or("invalid boid id")?
            .into_iter()
            .map(|v| v as u32)
            .collect())
    }
}
mod records;
pub use records::{create_envelope, create_record, replay_envelope, replay_record};

#[cfg(feature = "demo")]
mod demo;

mod crowd;
pub use crowd::Crowd;

mod analytic;
pub use analytic::{
    AntForaging, CellularAutomaton, EvolutionaryGame, Ising, LangtonsAnt, MinorityGame,
    Percolation, RandomWalk, Sugarscape, Traffic, UnboundedAnt, Voter,
};
