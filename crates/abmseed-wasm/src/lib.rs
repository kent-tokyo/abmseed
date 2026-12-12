//! Use bigint for seeds, Uint8Array for grids, BigUint64Array for seed lists.
use abmseed_models as m;
use m::Model;
use std::collections::HashMap;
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

/// Incremental mean and variance of finite observations.
#[wasm_bindgen]
pub struct OnlineStatistics(m::OnlineStatistics);

#[wasm_bindgen]
impl OnlineStatistics {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self(m::OnlineStatistics::new())
    }
    pub fn push(&mut self, observation: f64) -> Result<(), String> {
        Ok(self.0.push(observation)?)
    }
    #[wasm_bindgen(getter)]
    pub fn count(&self) -> u64 {
        self.0.count()
    }
    #[wasm_bindgen(getter)]
    pub fn mean(&self) -> Option<f64> {
        self.0.mean()
    }
    #[wasm_bindgen(getter)]
    pub fn population_variance(&self) -> Option<f64> {
        self.0.population_variance()
    }
    #[wasm_bindgen(getter)]
    pub fn sample_variance(&self) -> Option<f64> {
        self.0.sample_variance()
    }
}
impl Default for OnlineStatistics {
    fn default() -> Self {
        Self::new()
    }
}

/// Return paired bias, MAE, and RMSE as JSON.
#[wasm_bindgen]
pub fn error_metrics(simulated: Vec<f64>, observed: Vec<f64>) -> Result<String, String> {
    let result = m::error_metrics(&simulated, &observed)?;
    Ok(
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Return weighted bias, MAE, and RMSE for paired observations as JSON.
#[wasm_bindgen]
pub fn weighted_error_metrics(
    simulated: Vec<f64>,
    observed: Vec<f64>,
    weights: Vec<f64>,
) -> Result<String, String> {
    let result = m::weighted_error_metrics(&simulated, &observed, &weights)?;
    Ok(
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Bootstrap matched treatment-minus-baseline differences, returning JSON.
#[wasm_bindgen]
pub fn paired_bootstrap(
    baseline: Vec<f64>,
    treatment: Vec<f64>,
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> Result<String, String> {
    let result = m::paired_bootstrap_interval(&baseline, &treatment, seed, confidence, resamples)
        .ok_or("invalid paired observations or bootstrap settings")?;
    Ok(
        serde_json::json!({"mean": result.mean, "lower": result.lower, "upper": result.upper,
        "observations": result.observations, "confidence": result.confidence,
        "resamples": result.resamples, "seed": seed.to_string()})
        .to_string(),
    )
}

/// Sample quantiles using linear interpolation at rank p * (n - 1).
#[wasm_bindgen]
pub fn quantiles(values: Vec<f64>, probabilities: Vec<f64>) -> Result<Vec<f64>, String> {
    Ok(m::quantiles(&values, &probabilities)?)
}

/// Compute Pearson correlation of two matched finite series.
#[wasm_bindgen]
pub fn pearson_correlation(left: Vec<f64>, right: Vec<f64>) -> Result<f64, String> {
    m::pearson_correlation(&left, &right).ok_or_else(|| "invalid or constant paired series".into())
}

fn series<M: Model>(model: &mut M, steps: u32) -> String
where
    M::Output: serde::Serialize,
{
    let mut observations = Vec::new();
    model.run_observed(steps, |_, observation| observations.push(observation));
    m::json(&observations)
}

fn sampled<M: Model>(model: &mut M, steps: u32, interval: u32) -> Result<String, String>
where
    M::Output: serde::Serialize,
{
    let mut results = Vec::new();
    model.run_sampled(steps, interval, |step, observation| {
        results.push((step, observation))
    })?;
    Ok(m::json(&results))
}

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

/// Minimize a JavaScript objective over numeric parameter combinations.
#[wasm_bindgen]
pub fn grid_search(axes_json: &str, objective: &js_sys::Function) -> Result<String, JsValue> {
    let axes: Vec<Vec<f64>> =
        serde_json::from_str(axes_json).map_err(|error| JsValue::from_str(&error.to_string()))?;
    if axes.iter().flatten().any(|value| !value.is_finite()) {
        return Err(JsValue::from_str("parameter values must be finite"));
    }
    let result = m::grid_search(axes, |parameters| {
        let array = js_sys::Float64Array::from(parameters);
        objective
            .call1(&JsValue::UNDEFINED, &array.into())?
            .as_f64()
            .ok_or_else(|| JsValue::from_str("objective must return a number"))
    })
    .map_err(|error| match error {
        m::GridSearchError::Evaluation(error) => error,
        m::GridSearchError::NonFiniteScore => JsValue::from_str("objective score must be finite"),
        m::GridSearchError::CountOverflow => JsValue::from_str("candidate count overflow"),
    })?;
    let result = result.map(|result| {
        serde_json::json!({"parameters": result.parameters,
        "score": result.score, "evaluated": result.evaluated})
    });
    Ok(m::json(&result))
}

/// Lazily vary one numeric parameter at a time around a baseline.
#[wasm_bindgen]
pub struct OneAtATime(m::OneAtATime<f64>);
#[wasm_bindgen]
impl OneAtATime {
    #[wasm_bindgen(constructor)]
    pub fn new(baseline: Vec<f64>, axes_json: &str) -> Result<OneAtATime, String> {
        let axes: Vec<Vec<f64>> =
            serde_json::from_str(axes_json).map_err(|error| error.to_string())?;
        if baseline
            .iter()
            .chain(axes.iter().flatten())
            .any(|value| !value.is_finite())
        {
            return Err("parameter values must be finite".into());
        }
        Ok(Self(m::OneAtATime::new(baseline, axes)?))
    }
    /// Return a JSON [axis, parameters] pair, or undefined when exhausted.
    pub fn next_combination(&mut self) -> Option<String> {
        self.0.next().map(|candidate| m::json(&candidate))
    }
}

/// Rank numeric parameter candidates using a JavaScript objective.
#[wasm_bindgen]
pub fn rank_grid(
    axes_json: &str,
    limit: u32,
    objective: &js_sys::Function,
) -> Result<String, JsValue> {
    let axes: Vec<Vec<f64>> =
        serde_json::from_str(axes_json).map_err(|error| JsValue::from_str(&error.to_string()))?;
    if axes.iter().flatten().any(|value| !value.is_finite()) {
        return Err(JsValue::from_str("parameter values must be finite"));
    }
    let result = m::rank_grid(axes, limit as usize, |parameters| {
        let array = js_sys::Float64Array::from(parameters);
        objective
            .call1(&JsValue::UNDEFINED, &array.into())?
            .as_f64()
            .ok_or_else(|| JsValue::from_str("objective must return a number"))
    })
    .map_err(|error| match error {
        m::RankingError::ZeroLimit => JsValue::from_str("limit must be positive"),
        m::RankingError::Evaluation(error) => error,
        m::RankingError::NonFiniteScore => JsValue::from_str("objective score must be finite"),
        m::RankingError::CountOverflow => JsValue::from_str("candidate count overflow"),
    })?;
    let ranked: Vec<_> = result
        .ranked
        .into_iter()
        .map(|item| serde_json::json!({"parameters": item.parameters, "score": item.score}))
        .collect();
    Ok(serde_json::json!({"ranked": ranked, "evaluated": result.evaluated}).to_string())
}

/// Ordered string-payload events with queue-local cancellation IDs.
#[wasm_bindgen]
pub struct EventQueue {
    queue: m::Schedule<(u64, String)>,
    tickets: HashMap<u64, m::Ticket>,
    next_id: u64,
}
#[wasm_bindgen]
impl EventQueue {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self {
            queue: m::Schedule::default(),
            tickets: HashMap::new(),
            next_id: 0,
        }
    }
    pub fn schedule(&mut self, time: u64, priority: u16, payload: String) -> Result<u64, String> {
        let id = self.next_id;
        let next_id = id.checked_add(1).ok_or("event ID overflow")?;
        let ticket = self.queue.schedule(time, priority, (id, payload))?;
        self.tickets.insert(id, ticket);
        self.next_id = next_id;
        Ok(id)
    }
    pub fn cancel(&mut self, id: u64) -> Option<String> {
        let ticket = self.tickets.remove(&id)?;
        self.queue.cancel(ticket).map(|(_, payload)| payload)
    }
    /// Return a JSON event or undefined without removing it.
    pub fn peek(&self) -> Option<String> {
        self.queue.peek().map(|(time, priority, (id, payload))|
            serde_json::json!({"time": time.to_string(), "priority": priority, "id": id.to_string(), "payload": payload}).to_string())
    }
    /// Remove the next event and advance queue time.
    pub fn pop(&mut self) -> Option<String> {
        let priority = self.queue.peek()?.1;
        let (time, (id, payload)) = self.queue.pop()?;
        self.tickets.remove(&id);
        Some(serde_json::json!({"time": time.to_string(), "priority": priority, "id": id.to_string(), "payload": payload}).to_string())
    }
    #[wasm_bindgen(getter)]
    pub fn now(&self) -> u64 {
        self.queue.now()
    }
    #[wasm_bindgen(getter)]
    pub fn length(&self) -> usize {
        self.queue.len()
    }
}
impl Default for EventQueue {
    fn default() -> Self {
        Self::new()
    }
}

/// Rectangular grid with periodic eight-neighbor boundaries.
#[wasm_bindgen]
pub struct PeriodicGrid(m::Grid);
#[wasm_bindgen]
impl PeriodicGrid {
    #[wasm_bindgen(constructor)]
    pub fn new(width: u32, height: u32) -> Result<PeriodicGrid, String> {
        Ok(Self(m::Grid::new(width, height)?))
    }
    #[wasm_bindgen(getter)]
    pub fn area(&self) -> u32 {
        self.0.area()
    }
    pub fn index(&self, x: u32, y: u32) -> Option<u32> {
        self.0.index(x, y)
    }
    pub fn coordinates(&self, cell: u32) -> Option<Vec<u32>> {
        self.0.coordinates(cell).map(|(x, y)| vec![x, y])
    }
    pub fn neighbors(&self, cell: u32) -> Option<Vec<u32>> {
        self.0.neighbors(cell).map(Vec::from)
    }
}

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

/// Rectangular continuous space with periodic boundaries.
#[wasm_bindgen]
pub struct PeriodicSpace2D(m::PeriodicSpace2D);

#[wasm_bindgen]
impl PeriodicSpace2D {
    #[wasm_bindgen(constructor)]
    pub fn new(width: f64, height: f64) -> Result<Self, String> {
        Ok(Self(m::PeriodicSpace2D::new(width, height)?))
    }
    pub fn wrap(&self, x: f64, y: f64) -> Result<Vec<f64>, String> {
        Ok(self.0.wrap([x, y])?.to_vec())
    }
    pub fn distance(&self, ax: f64, ay: f64, bx: f64, by: f64) -> Result<f64, String> {
        Ok(self.0.distance([ax, ay], [bx, by])?)
    }
    /// Points are an interleaved Float64Array of x and y coordinates.
    pub fn within_radius(
        &self,
        x: f64,
        y: f64,
        points: Vec<f64>,
        radius: f64,
    ) -> Result<Vec<u32>, String> {
        let (pairs, remainder) = points.as_chunks::<2>();
        if !remainder.is_empty() {
            return Err("points require x,y pairs".into());
        }
        Ok(self
            .0
            .within_radius([x, y], pairs, radius)?
            .into_iter()
            .map(|index| index as u32)
            .collect())
    }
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

/// Return Cohen's dz for matched treatment-minus-baseline differences as JSON.
#[wasm_bindgen]
pub fn paired_effect_size(baseline: Vec<f64>, treatment: Vec<f64>) -> Result<String, String> {
    let result =
        m::paired_effect_size(&baseline, &treatment).ok_or("invalid pairs or zero variance")?;
    Ok(serde_json::json!({"observations": result.observations,
        "mean_difference": result.mean_difference, "sample_stddev": result.sample_stddev,
        "cohen_dz": result.cohen_dz})
    .to_string())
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

    /// Return JSON pairs of relative step and statistics at each interval.
    pub fn step_sampled(&mut self, steps: u32, interval: u32) -> Result<String, String> {
        sampled(&mut self.0, steps, interval)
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
pub struct Exchange(m::Exchange);

#[wasm_bindgen]
impl Exchange {
    #[wasm_bindgen(constructor)]
    pub fn new(population: u32, minimum: u64, seed: u64) -> Result<Exchange, String> {
        Ok(Self(m::Exchange::new(population, minimum, seed)?))
    }
    pub fn step(&mut self, steps: u32) -> String {
        m::json(&self.0.run(steps))
    }
    pub fn balances(&self) -> Vec<u64> {
        self.0.balances().to_vec()
    }
    pub fn checkpoint(&self) -> String {
        m::json(&self.0.checkpoint())
    }
    pub fn from_checkpoint(checkpoint: &str) -> Result<Exchange, String> {
        let checkpoint: m::ExchangeCheckpoint =
            serde_json::from_str(checkpoint).map_err(|error| error.to_string())?;
        Ok(Self(m::Exchange::from_checkpoint(checkpoint)?))
    }
}
#[wasm_bindgen]
pub fn market(buyers: u32, stock: u32, seed: u64, events: u32) -> Result<String, String> {
    Ok(m::json(
        &m::Market::new(buyers, stock, seed)?.run_events(events)?,
    ))
}

/// Stateful market with scheduled restocks and individual event processing.
#[wasm_bindgen]
pub struct Market(m::Market);
#[wasm_bindgen]
impl Market {
    #[wasm_bindgen(constructor)]
    pub fn new(buyers: u32, stock: u32, seed: u64) -> Result<Market, String> {
        Ok(Self(m::Market::new(buyers, stock, seed)?))
    }
    pub fn restock(&mut self, time: u64, quantity: u32) -> Result<(), String> {
        self.0.restock(time, quantity)?;
        Ok(())
    }
    pub fn leave(&mut self, id: u32) -> bool {
        self.0.leave(id)
    }
    /// Return a JSON event with its time as a decimal string, or JSON null.
    pub fn next_event(&mut self) -> Result<String, String> {
        let event = self
            .0
            .next_event()?
            .map(|(time, event)| serde_json::json!({"time": time.to_string(), "event": event}));
        Ok(m::json(&event))
    }
    pub fn run_events(&mut self, limit: u32) -> Result<String, String> {
        Ok(m::json(&self.0.run_events(limit)?))
    }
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

    /// Return JSON pairs of relative step and statistics at each interval.
    pub fn step_sampled(&mut self, steps: u32, interval: u32) -> Result<String, String> {
        sampled(&mut self.0, steps, interval)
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

/// Attach caller-supplied source provenance to a JSON experiment record.
#[wasm_bindgen]
pub fn create_envelope(record: &str, revision: String, dirty: bool) -> Result<String, String> {
    let record: m::ExperimentRecord =
        serde_json::from_str(record).map_err(|error| error.to_string())?;
    Ok(m::json(&m::ExperimentEnvelope::new(
        record, revision, dirty,
    )?))
}

/// Replay a JSON envelope after validating its format and revision syntax.
#[wasm_bindgen]
pub fn replay_envelope(envelope: &str) -> Result<String, String> {
    let envelope: m::ExperimentEnvelope =
        serde_json::from_str(envelope).map_err(|error| error.to_string())?;
    Ok(m::json(&envelope.replay()?))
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

    /// Return JSON pairs of relative step and statistics at each interval.
    pub fn step_sampled(&mut self, steps: u32, interval: u32) -> Result<String, String> {
        sampled(&mut self.0, steps, interval)
    }
    pub fn snapshot(&self) -> String {
        m::json(&self.0.snapshot())
    }
}
