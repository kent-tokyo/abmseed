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
    if bound == 0 {
        return Err("bound must be positive".into());
    }
    Ok(m::sample(seed, tick, agent, stream, bound))
}

/// Draw one value per agent in input order.
#[wasm_bindgen]
pub fn random_draws(seed: u64, tick: u64, agents: Vec<u32>, stream: u32) -> Vec<u64> {
    agents
        .into_iter()
        .map(|agent| m::draw(seed, tick, agent, stream))
        .collect()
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
    if bound == 0 {
        return Err("bound must be positive".into());
    }
    Ok(agents
        .into_iter()
        .map(|agent| m::sample(seed, tick, agent, stream, bound))
        .collect())
}

fn series<M: Model>(model: &mut M, steps: u32) -> String
where
    M::Output: serde::Serialize,
{
    let mut observations = Vec::new();
    model.run_observed(steps, |_, observation| observations.push(observation));
    m::json(&observations)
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
        series(&mut self.0, steps)
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
    /// Serialize the current simulation state as JSON.
    pub fn checkpoint(&self) -> String {
        m::json(&self.0.checkpoint())
    }
    /// Restore a simulation from a checkpoint created by the same version.
    pub fn from_checkpoint(checkpoint: &str) -> Result<Schelling, String> {
        let checkpoint: m::SchellingCheckpoint =
            serde_json::from_str(checkpoint).map_err(|error| error.to_string())?;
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
#[wasm_bindgen]
pub fn exchange(population: u32, minimum: u64, seed: u64, steps: u32) -> Result<String, String> {
    Ok(m::json(
        &m::Exchange::new(population, minimum, seed)?.run(steps),
    ))
}
#[wasm_bindgen]
pub fn market(buyers: u32, stock: u32, seed: u64, events: u32) -> Result<String, String> {
    Ok(m::json(
        &m::Market::new(buyers, stock, seed)?.run_events(events)?,
    ))
}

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
        series(&mut self.0, steps)
    }
    pub fn snapshot(&self) -> String {
        m::json(&self.0.snapshot())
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
#[wasm_bindgen]
pub fn create_record(
    width: u32,
    height: u32,
    density: u32,
    thresholds: Vec<u8>,
    seed: u64,
    steps: u32,
) -> Result<String, String> {
    let thresholds = thresholds
        .try_into()
        .map_err(|_| "expected two thresholds")?;
    Ok(m::json(&m::ExperimentRecord::new(
        width,
        height,
        pct(density)?,
        thresholds,
        seed,
        steps,
    )?))
}
#[wasm_bindgen]
pub fn replay_record(record: &str) -> Result<String, String> {
    let record: m::ExperimentRecord = serde_json::from_str(record).map_err(|e| e.to_string())?;
    Ok(m::json(&record.replay()?))
}

#[cfg(feature = "demo")]
mod demo;

#[wasm_bindgen]
pub struct Crowd(m::Crowd);
#[wasm_bindgen]
impl Crowd {
    #[wasm_bindgen(constructor)]
    pub fn new(config_json: &str, people_json: &str) -> Result<Self, String> {
        let config = serde_json::from_str(config_json).map_err(|err| err.to_string())?;
        let people = serde_json::from_str(people_json).map_err(|err| err.to_string())?;
        Ok(Self(m::Crowd::new(config, people)?))
    }
    pub fn step(&mut self, steps: u32) -> String {
        m::json(&self.0.run(steps))
    }
    /// JSON statistics after each completed step.
    pub fn step_series(&mut self, steps: u32) -> String {
        series(&mut self.0, steps)
    }
    pub fn snapshot(&self) -> String {
        m::json(&self.0.snapshot())
    }
}
