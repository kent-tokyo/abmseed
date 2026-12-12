//! Use bigint for seeds, Uint8Array for grids, BigUint64Array for seed lists.
use abmseed_models as m;
use m::Model;
use wasm_bindgen::prelude::*;

/// An undirected graph with stable node IDs and sorted neighbors.
#[wasm_bindgen]
pub struct Graph(m::Graph);

#[wasm_bindgen]
impl Graph {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self(m::Graph::new())
    }
    pub fn add_node(&mut self) -> Result<u32, String> {
        Ok(self.0.add_node()?)
    }
    /// Remove a node and its edges, preserving remaining IDs.
    pub fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Return a shortest path or undefined for disconnected nodes.
    pub fn shortest_path(&self, start: u32, end: u32) -> Result<Option<Vec<u32>>, String> {
        Ok(self.0.shortest_path(start, end)?)
    }
    /// JSON array of components, ordered by ascending node IDs.
    pub fn connected_components(&self) -> String {
        m::json(&self.0.connected_components())
    }
    pub fn add_edge(&mut self, a: u32, b: u32) -> Result<bool, String> {
        Ok(self.0.add_edge(a, b)?)
    }
    pub fn remove_edge(&mut self, a: u32, b: u32) -> Result<bool, String> {
        Ok(self.0.remove_edge(a, b)?)
    }
    pub fn neighbors(&self, node: u32) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .neighbors(node)
            .ok_or("invalid node ID")?
            .iter()
            .copied()
            .collect())
    }
    #[wasm_bindgen(getter)]
    pub fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[wasm_bindgen(getter)]
    pub fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}

impl Default for Graph {
    fn default() -> Self {
        Self::new()
    }
}

/// Directed graph with stable node IDs and ordered adjacency.
#[wasm_bindgen]
pub struct DirectedGraph(m::DirectedGraph);
#[wasm_bindgen]
impl DirectedGraph {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self(m::DirectedGraph::new())
    }
    pub fn add_node(&mut self) -> Result<u32, String> {
        Ok(self.0.add_node()?)
    }
    pub fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Follow outgoing edges to a shortest path, or undefined if disconnected.
    pub fn shortest_path(&self, start: u32, end: u32) -> Result<Option<Vec<u32>>, String> {
        Ok(self.0.shortest_path(start, end)?)
    }
    /// JSON array of components after ignoring edge direction.
    pub fn weakly_connected_components(&self) -> String {
        m::json(&self.0.weakly_connected_components())
    }
    pub fn add_edge(&mut self, from: u32, to: u32) -> Result<bool, String> {
        Ok(self.0.add_edge(from, to)?)
    }
    pub fn remove_edge(&mut self, from: u32, to: u32) -> Result<bool, String> {
        Ok(self.0.remove_edge(from, to)?)
    }
    pub fn successors(&self, node: u32) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .successors(node)
            .ok_or("invalid node ID")?
            .iter()
            .copied()
            .collect())
    }
    pub fn predecessors(&self, node: u32) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .predecessors(node)
            .ok_or("invalid node ID")?
            .iter()
            .copied()
            .collect())
    }
    #[wasm_bindgen(getter)]
    pub fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[wasm_bindgen(getter)]
    pub fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}
impl Default for DirectedGraph {
    fn default() -> Self {
        Self::new()
    }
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
