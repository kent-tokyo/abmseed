//! The GIL is only needed for conversion, not the actual simulation.
use abmseed_models as m;
use m::Model;
use pyo3::types::PyBytes;
use pyo3::{
    exceptions::{PyOverflowError, PyRuntimeError, PyValueError},
    prelude::*,
};
use std::collections::HashMap;
fn value<T>(r: Result<T, &'static str>) -> PyResult<T> {
    r.map_err(PyValueError::new_err)
}
fn decoded(py: Python<'_>, s: String) -> PyResult<Bound<'_, PyAny>> {
    py.import("json")?.call_method1("loads", (s,))
}

fn series<M: Model>(model: &mut M, steps: u32) -> String
where
    M::Output: serde::Serialize,
{
    let mut observations = Vec::new();
    model.run_observed(steps, |_, observation| observations.push(observation));
    m::json(&observations)
}

/// Verify a small deterministic simulation after installation.
#[pyfunction]
fn self_check(py: Python<'_>) -> PyResult<()> {
    let ok = py.detach(|| {
        let mut town = m::Schelling::from_cells(3, 3, vec![1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17)
            .map_err(PyRuntimeError::new_err)?;
        town.step();
        Ok::<_, PyErr>(
            town.snapshot() == [1, 0, 2, 2, 2, 2, 0, 1, 0]
                && town.agent_positions() == [0, 7, 2, 3, 4, 5]
                && town.observe().moves == 1,
        )
    })?;
    if !ok {
        return Err(PyRuntimeError::new_err(
            "abmseed installation self-check failed",
        ));
    }
    Ok(())
}

fn sampled<M: Model>(model: &mut M, steps: u32, interval: u32) -> Result<String, &'static str>
where
    M::Output: serde::Serialize,
{
    let mut results = Vec::new();
    model.run_sampled(steps, interval, |step, observation| {
        results.push((step, observation))
    })?;
    Ok(m::json(&results))
}

/// Lazily iterate the Cartesian product of numeric parameter axes.
#[pyclass(module = "abmseed")]
struct ParameterGrid(m::ParameterGrid<f64>);
#[pymethods]
impl ParameterGrid {
    #[new]
    fn new(axes: Vec<Vec<f64>>) -> Self {
        Self(m::ParameterGrid::new(axes))
    }
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }
    fn __next__(&mut self) -> Option<Vec<f64>> {
        self.0.next()
    }
}

/// Lazily vary one numeric parameter at a time around a baseline.
#[pyclass(module = "abmseed")]
struct OneAtATime(m::OneAtATime<f64>);
#[pymethods]
impl OneAtATime {
    #[new]
    fn new(baseline: Vec<f64>, axes: Vec<Vec<f64>>) -> PyResult<Self> {
        if baseline
            .iter()
            .chain(axes.iter().flatten())
            .any(|value| !value.is_finite())
        {
            return Err(PyValueError::new_err("parameter values must be finite"));
        }
        Ok(Self(value(m::OneAtATime::new(baseline, axes))?))
    }
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }
    fn __next__(&mut self) -> Option<(Option<usize>, Vec<f64>)> {
        self.0.next()
    }
}

/// Minimize a Python objective over numeric parameter combinations.
#[pyfunction]
fn grid_search<'py>(
    py: Python<'py>,
    axes: Vec<Vec<f64>>,
    objective: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    if axes.iter().flatten().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err("parameter values must be finite"));
    }
    let result = m::grid_search(axes, |parameters| {
        objective.call1((parameters.to_vec(),))?.extract::<f64>()
    })
    .map_err(|error| match error {
        m::GridSearchError::Evaluation(error) => error,
        m::GridSearchError::NonFiniteScore => {
            PyValueError::new_err("objective score must be finite")
        }
        m::GridSearchError::CountOverflow => PyOverflowError::new_err("candidate count overflow"),
    })?;
    let result = result.map(|result| {
        serde_json::json!({"parameters": result.parameters,
        "score": result.score, "evaluated": result.evaluated})
    });
    decoded(py, m::json(&result))
}

/// Rank numeric parameter candidates by a Python objective.
#[pyfunction]
fn rank_grid<'py>(
    py: Python<'py>,
    axes: Vec<Vec<f64>>,
    limit: usize,
    objective: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    if axes.iter().flatten().any(|value| !value.is_finite()) {
        return Err(PyValueError::new_err("parameter values must be finite"));
    }
    let result = m::rank_grid(axes, limit, |parameters| {
        objective.call1((parameters.to_vec(),))?.extract::<f64>()
    })
    .map_err(|error| match error {
        m::RankingError::ZeroLimit => PyValueError::new_err("limit must be positive"),
        m::RankingError::Evaluation(error) => error,
        m::RankingError::NonFiniteScore => PyValueError::new_err("objective score must be finite"),
        m::RankingError::CountOverflow => PyOverflowError::new_err("candidate count overflow"),
    })?;
    let ranked: Vec<_> = result
        .ranked
        .into_iter()
        .map(|item| serde_json::json!({"parameters": item.parameters, "score": item.score}))
        .collect();
    decoded(
        py,
        serde_json::json!({"ranked": ranked, "evaluated": result.evaluated}).to_string(),
    )
}

/// Ordered events with queue-local cancellation IDs and string payloads.
#[pyclass(module = "abmseed")]
struct EventQueue {
    queue: m::Schedule<(u64, String)>,
    tickets: HashMap<u64, m::Ticket>,
    next_id: u64,
}
#[pymethods]
impl EventQueue {
    #[new]
    fn new() -> Self {
        Self {
            queue: m::Schedule::default(),
            tickets: HashMap::new(),
            next_id: 0,
        }
    }
    fn schedule(&mut self, time: u64, priority: u16, payload: String) -> PyResult<u64> {
        let id = self.next_id;
        let next_id = id
            .checked_add(1)
            .ok_or_else(|| PyValueError::new_err("event ID overflow"))?;
        let ticket = value(self.queue.schedule(time, priority, (id, payload)))?;
        self.tickets.insert(id, ticket);
        self.next_id = next_id;
        Ok(id)
    }
    fn cancel(&mut self, id: u64) -> Option<String> {
        let ticket = self.tickets.remove(&id)?;
        self.queue.cancel(ticket).map(|(_, payload)| payload)
    }
    /// Return (time, priority, ID, payload) without removing the event.
    fn peek(&self) -> Option<(u64, u16, u64, String)> {
        self.queue
            .peek()
            .map(|(time, priority, (id, payload))| (time, priority, *id, payload.clone()))
    }
    /// Remove the next event and advance the queue time.
    fn pop(&mut self) -> Option<(u64, u16, u64, String)> {
        let priority = self.queue.peek()?.1;
        let (time, (id, payload)) = self.queue.pop()?;
        self.tickets.remove(&id);
        Some((time, priority, id, payload))
    }
    #[getter]
    fn now(&self) -> u64 {
        self.queue.now()
    }
    fn __len__(&self) -> usize {
        self.queue.len()
    }
}

/// Rectangular grid with periodic eight-neighbor boundaries.
#[pyclass(module = "abmseed")]
struct PeriodicGrid(m::Grid);
#[pymethods]
impl PeriodicGrid {
    #[new]
    fn new(width: u32, height: u32) -> PyResult<Self> {
        Ok(Self(value(m::Grid::new(width, height))?))
    }
    #[getter]
    fn area(&self) -> u32 {
        self.0.area()
    }
    fn index(&self, x: u32, y: u32) -> Option<u32> {
        self.0.index(x, y)
    }
    fn coordinates(&self, cell: u32) -> Option<(u32, u32)> {
        self.0.coordinates(cell)
    }
    fn neighbors(&self, cell: u32) -> Option<Vec<u32>> {
        self.0.neighbors(cell).map(Vec::from)
    }
}

/// An undirected graph with stable node IDs and sorted neighbors.
#[pyclass(module = "abmseed")]
struct Graph(m::Graph);

#[pymethods]
impl Graph {
    #[new]
    fn new() -> Self {
        Self(m::Graph::new())
    }
    fn add_node(&mut self) -> PyResult<u32> {
        value(self.0.add_node())
    }
    /// Remove a node and all its incident edges without reusing its ID.
    fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Return a shortest path, None if disconnected, or an error for an invalid ID.
    fn shortest_path(&self, start: u32, end: u32) -> PyResult<Option<Vec<u32>>> {
        value(self.0.shortest_path(start, end))
    }
    /// Return connected components in ascending node-ID order.
    fn connected_components(&self) -> Vec<Vec<u32>> {
        self.0.connected_components()
    }
    fn add_edge(&mut self, a: u32, b: u32) -> PyResult<bool> {
        value(self.0.add_edge(a, b))
    }
    fn remove_edge(&mut self, a: u32, b: u32) -> PyResult<bool> {
        value(self.0.remove_edge(a, b))
    }
    fn neighbors(&self, node: u32) -> PyResult<Vec<u32>> {
        self.0
            .neighbors(node)
            .map(|nodes| nodes.iter().copied().collect())
            .ok_or_else(|| PyValueError::new_err("invalid node ID"))
    }
    #[getter]
    fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[getter]
    fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}

/// Directed graph with stable node IDs and ordered adjacency.
#[pyclass(module = "abmseed")]
struct DirectedGraph(m::DirectedGraph);
#[pymethods]
impl DirectedGraph {
    #[new]
    fn new() -> Self {
        Self(m::DirectedGraph::new())
    }
    fn add_node(&mut self) -> PyResult<u32> {
        value(self.0.add_node())
    }
    fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Follow outgoing edges to a shortest path, or None if disconnected.
    fn shortest_path(&self, start: u32, end: u32) -> PyResult<Option<Vec<u32>>> {
        value(self.0.shortest_path(start, end))
    }
    /// Return components after ignoring edge direction.
    fn weakly_connected_components(&self) -> Vec<Vec<u32>> {
        self.0.weakly_connected_components()
    }
    fn add_edge(&mut self, from: u32, to: u32) -> PyResult<bool> {
        value(self.0.add_edge(from, to))
    }
    fn remove_edge(&mut self, from: u32, to: u32) -> PyResult<bool> {
        value(self.0.remove_edge(from, to))
    }
    fn successors(&self, node: u32) -> PyResult<Vec<u32>> {
        self.0
            .successors(node)
            .map(|nodes| nodes.iter().copied().collect())
            .ok_or_else(|| PyValueError::new_err("invalid node ID"))
    }
    fn predecessors(&self, node: u32) -> PyResult<Vec<u32>> {
        self.0
            .predecessors(node)
            .map(|nodes| nodes.iter().copied().collect())
            .ok_or_else(|| PyValueError::new_err("invalid node ID"))
    }
    #[getter]
    fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[getter]
    fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}

/// Rectangular continuous space with periodic boundaries.
#[pyclass(module = "abmseed")]
struct PeriodicSpace2D(m::PeriodicSpace2D);

#[pymethods]
impl PeriodicSpace2D {
    #[new]
    fn new(width: f64, height: f64) -> PyResult<Self> {
        Ok(Self(value(m::PeriodicSpace2D::new(width, height))?))
    }
    fn wrap(&self, point: [f64; 2]) -> PyResult<(f64, f64)> {
        let [x, y] = value(self.0.wrap(point))?;
        Ok((x, y))
    }
    fn distance(&self, a: [f64; 2], b: [f64; 2]) -> PyResult<f64> {
        value(self.0.distance(a, b))
    }
    fn within_radius(
        &self,
        center: [f64; 2],
        points: Vec<[f64; 2]>,
        radius: f64,
    ) -> PyResult<Vec<usize>> {
        value(self.0.within_radius(center, &points, radius))
    }
}

/// Draw a reproducible 64-bit value for a seed, tick, agent, and stream.
#[pyfunction]
fn random_draw(seed: u64, tick: u64, agent: u32, stream: u32) -> u64 {
    m::draw(seed, tick, agent, stream)
}

/// Sample uniformly from [0, bound) for a seed, tick, agent, and stream.
#[pyfunction]
fn random_sample(seed: u64, tick: u64, agent: u32, stream: u32, bound: u32) -> PyResult<u32> {
    if bound == 0 {
        return Err(PyValueError::new_err("bound must be positive"));
    }
    Ok(m::sample(seed, tick, agent, stream, bound))
}

/// Draw one value per agent, preserving input order and duplicate IDs.
#[pyfunction]
fn random_draws(py: Python<'_>, seed: u64, tick: u64, agents: Vec<u32>, stream: u32) -> Vec<u64> {
    py.detach(|| {
        agents
            .into_iter()
            .map(|agent| m::draw(seed, tick, agent, stream))
            .collect()
    })
}

/// Sample one bounded value per agent, preserving input order and duplicate IDs.
#[pyfunction]
fn random_samples(
    py: Python<'_>,
    seed: u64,
    tick: u64,
    agents: Vec<u32>,
    stream: u32,
    bound: u32,
) -> PyResult<Vec<u32>> {
    if bound == 0 {
        return Err(PyValueError::new_err("bound must be positive"));
    }
    Ok(py.detach(|| {
        agents
            .into_iter()
            .map(|agent| m::sample(seed, tick, agent, stream, bound))
            .collect()
    }))
}

/// Incrementally compute the mean and variance of finite observations.
#[pyclass(module = "abmseed")]
struct OnlineStatistics(m::OnlineStatistics);

#[pymethods]
impl OnlineStatistics {
    #[new]
    fn new() -> Self {
        Self(m::OnlineStatistics::new())
    }
    fn push(&mut self, observation: f64) -> PyResult<()> {
        value(self.0.push(observation))
    }
    #[getter]
    fn count(&self) -> u64 {
        self.0.count()
    }
    #[getter]
    fn mean(&self) -> Option<f64> {
        self.0.mean()
    }
    #[getter]
    fn population_variance(&self) -> Option<f64> {
        self.0.population_variance()
    }
    #[getter]
    fn sample_variance(&self) -> Option<f64> {
        self.0.sample_variance()
    }
}

/// Compare paired simulated and observed values using bias, MAE, and RMSE.
#[pyfunction]
fn error_metrics(
    py: Python<'_>,
    simulated: Vec<f64>,
    observed: Vec<f64>,
) -> PyResult<Bound<'_, PyAny>> {
    let result = value(py.detach(|| m::error_metrics(&simulated, &observed)))?;
    decoded(
        py,
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Bootstrap matched treatment-minus-baseline differences.
#[pyfunction]
fn paired_bootstrap(
    py: Python<'_>,
    baseline: Vec<f64>,
    treatment: Vec<f64>,
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> PyResult<Bound<'_, PyAny>> {
    let result = py
        .detach(|| m::paired_bootstrap_interval(&baseline, &treatment, seed, confidence, resamples))
        .ok_or_else(|| {
            PyValueError::new_err("invalid paired observations or bootstrap settings")
        })?;
    decoded(
        py,
        serde_json::json!({"mean": result.mean, "lower": result.lower, "upper": result.upper,
        "observations": result.observations, "confidence": result.confidence,
        "resamples": result.resamples, "seed": seed.to_string()})
        .to_string(),
    )
}

/// Compute Cohen's dz for matched treatment-minus-baseline differences.
#[pyfunction]
fn paired_effect_size(
    py: Python<'_>,
    baseline: Vec<f64>,
    treatment: Vec<f64>,
) -> PyResult<Bound<'_, PyAny>> {
    let result = py
        .detach(|| m::paired_effect_size(&baseline, &treatment))
        .ok_or_else(|| PyValueError::new_err("invalid pairs or zero variance"))?;
    decoded(
        py,
        serde_json::json!({"observations": result.observations,
        "mean_difference": result.mean_difference, "sample_stddev": result.sample_stddev,
        "cohen_dz": result.cohen_dz})
        .to_string(),
    )
}

/// Compare paired observations using weighted bias, MAE, and RMSE.
#[pyfunction]
fn weighted_error_metrics(
    py: Python<'_>,
    simulated: Vec<f64>,
    observed: Vec<f64>,
    weights: Vec<f64>,
) -> PyResult<Bound<'_, PyAny>> {
    let result = value(py.detach(|| m::weighted_error_metrics(&simulated, &observed, &weights)))?;
    decoded(
        py,
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Sample quantiles using linear interpolation at rank p * (n - 1).
#[pyfunction]
fn quantiles(py: Python<'_>, values: Vec<f64>, probabilities: Vec<f64>) -> PyResult<Vec<f64>> {
    value(py.detach(|| m::quantiles(&values, &probabilities)))
}

/// Compute Pearson correlation of two matched finite series.
#[pyfunction]
fn pearson_correlation(py: Python<'_>, left: Vec<f64>, right: Vec<f64>) -> PyResult<f64> {
    py.detach(|| m::pearson_correlation(&left, &right))
        .ok_or_else(|| PyValueError::new_err("invalid or constant paired series"))
}

#[pyclass(module = "abmseed")]
struct Schelling(m::Schelling);
#[pymethods]
impl Schelling {
    #[new]
    fn new(width: u32, height: u32, density: u8, threshold: u8, seed: u64) -> PyResult<Self> {
        Ok(Self(value(m::Schelling::new(
            width, height, density, threshold, seed,
        ))?))
    }
    #[staticmethod]
    fn from_cells(
        width: u32,
        height: u32,
        cells: Vec<u8>,
        threshold: u8,
        seed: u64,
    ) -> PyResult<Self> {
        Ok(Self(value(m::Schelling::from_cells(
            width, height, cells, threshold, seed,
        ))?))
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, self.0.snapshot())
    }
    /// Return a JSON-serializable checkpoint with stable agent IDs.
    fn checkpoint<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.checkpoint()))
    }
    /// Restore a checkpoint previously returned by checkpoint().
    #[staticmethod]
    fn from_checkpoint(checkpoint: &Bound<'_, PyAny>) -> PyResult<Self> {
        let json: String = checkpoint
            .py()
            .import("json")?
            .call_method1("dumps", (checkpoint,))?
            .extract()?;
        let checkpoint: m::SchellingCheckpoint = serde_json::from_str(&json)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Self(value(m::Schelling::from_checkpoint(checkpoint))?))
    }
    /// Return a read-only NumPy uint8 array with shape (height, width).
    fn snapshot_numpy<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        let bytes = PyBytes::new(py, self.0.snapshot());
        let array = py
            .import("numpy")?
            .call_method1("frombuffer", (bytes, "uint8"))?;
        let (width, height) = self.0.dimensions();
        array.call_method1("reshape", (height, width))
    }
    /// Row-major cell index for each stable agent ID.
    fn agent_positions(&self) -> Vec<u32> {
        self.0.agent_positions().to_vec()
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    /// Return statistics after each completed step.
    fn step_series<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| series(&mut self.0, steps)))
    }

    /// Return [relative step, statistics] at each observation interval.
    fn step_sampled<'py>(
        &mut self,
        py: Python<'py>,
        steps: u32,
        interval: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        decoded(
            py,
            value(py.detach(|| sampled(&mut self.0, steps, interval)))?,
        )
    }
    fn step_traced<'py>(&mut self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.step_traced())))
    }
    fn first_divergence<'py>(
        &self,
        py: Python<'py>,
        other_threshold: u8,
        steps: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        decoded(
            py,
            m::json(&value(
                py.detach(|| self.0.first_divergence(other_threshold, steps)),
            )?),
        )
    }
}
#[pyfunction]
fn compare(
    py: Python<'_>,
    width: u32,
    height: u32,
    density: u8,
    thresholds: [u8; 2],
    seeds: Vec<u64>,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    decoded(
        py,
        m::json(&value(py.detach(|| {
            m::compare(width, height, density, thresholds, &seeds, steps)
        }))?),
    )
}

/// Run each threshold with each seed, retaining input order and duplicates.
#[pyfunction]
fn schelling_sweep(
    py: Python<'_>,
    width: u32,
    height: u32,
    density: u8,
    thresholds: Vec<u8>,
    seeds: Vec<u64>,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    if thresholds.is_empty() || seeds.is_empty() {
        return Err(PyValueError::new_err(
            "thresholds and seeds must be nonempty",
        ));
    }
    let results = value(py.detach(|| {
        thresholds
            .iter()
            .map(|&threshold| {
                m::sweep(&seeds, |seed| {
                    let mut town = m::Schelling::new(width, height, density, threshold, seed)?;
                    Ok((seed.to_string(), town.run(steps)))
                })
                .into_iter()
                .collect::<Result<Vec<_>, &'static str>>()
                .map(|replicas| (threshold, replicas))
            })
            .collect::<Result<Vec<_>, &'static str>>()
    }))?;
    decoded(py, m::json(&results))
}

/// Estimate a percentile bootstrap interval for the mean of finite observations.
#[pyfunction]
fn bootstrap_mean(
    py: Python<'_>,
    values: Vec<f64>,
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> PyResult<Bound<'_, PyAny>> {
    let result = py
        .detach(|| m::bootstrap_mean_interval(&values, seed, confidence, resamples))
        .ok_or_else(|| {
            PyValueError::new_err("invalid observations, confidence, or resample count")
        })?;
    decoded(
        py,
        serde_json::json!({
            "mean": result.mean,
            "lower": result.lower,
            "upper": result.upper,
            "observations": result.observations,
            "confidence": result.confidence,
            "resamples": result.resamples,
            "seed": seed.to_string(),
        })
        .to_string(),
    )
}
#[pyfunction]
fn exchange(
    py: Python<'_>,
    population: u32,
    minimum: u64,
    seed: u64,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    let mut e = value(m::Exchange::new(population, minimum, seed))?;
    decoded(py, m::json(&py.detach(|| e.run(steps))))
}

#[pyclass(module = "abmseed")]
struct Exchange(m::Exchange);

#[pymethods]
impl Exchange {
    #[new]
    fn new(population: u32, minimum: u64, seed: u64) -> PyResult<Self> {
        Ok(Self(value(m::Exchange::new(population, minimum, seed))?))
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    fn balances(&self) -> Vec<u64> {
        self.0.balances().to_vec()
    }
    fn checkpoint<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.checkpoint()))
    }
    #[staticmethod]
    fn from_checkpoint(checkpoint: &Bound<'_, PyAny>) -> PyResult<Self> {
        let json: String = checkpoint
            .py()
            .import("json")?
            .call_method1("dumps", (checkpoint,))?
            .extract()?;
        let checkpoint: m::ExchangeCheckpoint = serde_json::from_str(&json)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Self(value(m::Exchange::from_checkpoint(checkpoint))?))
    }
}

/// Run independent exchange simulations for each seed in input order.
#[pyfunction]
fn exchange_batch(
    py: Python<'_>,
    population: u32,
    minimum: u64,
    seeds: Vec<u64>,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    let results = value(py.detach(|| {
        m::sweep(&seeds, |seed| {
            let mut model = m::Exchange::new(population, minimum, seed)?;
            Ok((seed.to_string(), model.run(steps)))
        })
        .into_iter()
        .collect::<Result<Vec<_>, &'static str>>()
    }))?;
    decoded(py, m::json(&results))
}
#[pyfunction]
fn market(
    py: Python<'_>,
    buyers: u32,
    stock: u32,
    seed: u64,
    events: u32,
) -> PyResult<Bound<'_, PyAny>> {
    decoded(
        py,
        m::json(&value(py.detach(|| {
            m::Market::new(buyers, stock, seed)?.run_events(events)
        }))?),
    )
}

/// Stateful market with scheduled restocks and individual event processing.
#[pyclass(module = "abmseed")]
struct Market(m::Market);
#[pymethods]
impl Market {
    #[new]
    fn new(buyers: u32, stock: u32, seed: u64) -> PyResult<Self> {
        Ok(Self(value(m::Market::new(buyers, stock, seed))?))
    }
    fn restock(&mut self, time: u64, quantity: u32) -> PyResult<()> {
        value(self.0.restock(time, quantity))?;
        Ok(())
    }
    fn leave(&mut self, id: u32) -> bool {
        self.0.leave(id)
    }
    fn next_event<'py>(&mut self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        let event = value(self.0.next_event())?
            .map(|(time, event)| serde_json::json!({"time": time.to_string(), "event": event}));
        decoded(py, m::json(&event))
    }
    fn run_events<'py>(&mut self, py: Python<'py>, limit: u32) -> PyResult<Bound<'py, PyAny>> {
        let stats = value(py.detach(|| self.0.run_events(limit)))?;
        decoded(py, m::json(&stats))
    }
}
#[pyclass(module = "abmseed")]
struct Flock(m::Flock);
#[pymethods]
impl Flock {
    #[new]
    fn new(
        width: f64,
        height: f64,
        radius: f64,
        separation: f64,
        speed: f64,
        dt: f64,
        boids: Vec<(f64, f64, f64, f64)>,
    ) -> PyResult<Self> {
        let config = m::FlockConfig {
            width,
            height,
            radius,
            separation,
            speed,
            dt,
        };
        let boids = boids
            .into_iter()
            .map(|(x, y, vx, vy)| m::Boid { x, y, vx, vy })
            .collect();
        Ok(Self(value(m::Flock::new(config, boids))?))
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    /// Return statistics after each completed step.
    fn step_series<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| series(&mut self.0, steps)))
    }

    /// Return [relative step, statistics] at each observation interval.
    fn step_sampled<'py>(
        &mut self,
        py: Python<'py>,
        steps: u32,
        interval: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        decoded(
            py,
            value(py.detach(|| sampled(&mut self.0, steps, interval)))?,
        )
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
    /// Return a JSON-serializable checkpoint.
    fn checkpoint<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.checkpoint()))
    }
    /// Restore a checkpoint created by the same engine version.
    #[staticmethod]
    fn from_checkpoint(checkpoint: &Bound<'_, PyAny>) -> PyResult<Self> {
        let json: String = checkpoint
            .py()
            .import("json")?
            .call_method1("dumps", (checkpoint,))?
            .extract()?;
        let checkpoint: m::FlockCheckpoint = serde_json::from_str(&json)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Self(value(m::Flock::from_checkpoint(checkpoint))?))
    }
    fn neighbors(&self, id: usize) -> PyResult<Vec<usize>> {
        self.0
            .neighbors(id)
            .ok_or_else(|| PyValueError::new_err("invalid boid id"))
    }
}
#[pyfunction]
fn create_record(
    py: Python<'_>,
    width: u32,
    height: u32,
    density: u8,
    thresholds: [u8; 2],
    seed: u64,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    decoded(
        py,
        m::json(&value(m::ExperimentRecord::new(
            width, height, density, thresholds, seed, steps,
        ))?),
    )
}
#[pyfunction]
fn replay_record<'py>(py: Python<'py>, record: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let json: String = py
        .import("json")?
        .call_method1("dumps", (record,))?
        .extract()?;
    let record: m::ExperimentRecord =
        serde_json::from_str(&json).map_err(|e| PyValueError::new_err(e.to_string()))?;
    let result = value(py.detach(|| record.replay()))?;
    decoded(py, m::json(&result))
}

/// Attach caller-supplied source provenance to an experiment record.
#[pyfunction]
fn create_envelope<'py>(
    py: Python<'py>,
    record: &Bound<'py, PyAny>,
    revision: String,
    dirty: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let json: String = py
        .import("json")?
        .call_method1("dumps", (record,))?
        .extract()?;
    let record: m::ExperimentRecord =
        serde_json::from_str(&json).map_err(|error| PyValueError::new_err(error.to_string()))?;
    decoded(
        py,
        m::json(&value(m::ExperimentEnvelope::new(record, revision, dirty))?),
    )
}

/// Replay an envelope after validating its format and source revision syntax.
#[pyfunction]
fn replay_envelope<'py>(
    py: Python<'py>,
    envelope: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let json: String = py
        .import("json")?
        .call_method1("dumps", (envelope,))?
        .extract()?;
    let envelope: m::ExperimentEnvelope =
        serde_json::from_str(&json).map_err(|error| PyValueError::new_err(error.to_string()))?;
    let result = value(py.detach(|| envelope.replay()))?;
    decoded(py, m::json(&result))
}
#[pyclass(module = "abmseed")]
struct Crowd(m::Crowd);
#[pymethods]
impl Crowd {
    #[new]
    fn new(config_json: &str, people_json: &str) -> PyResult<Self> {
        let config = serde_json::from_str(config_json)
            .map_err(|err| PyValueError::new_err(err.to_string()))?;
        let people = serde_json::from_str(people_json)
            .map_err(|err| PyValueError::new_err(err.to_string()))?;
        Ok(Self(value(m::Crowd::new(config, people))?))
    }
    /// Create a crowd from Python dictionaries and lists.
    #[staticmethod]
    fn from_data(config: &Bound<'_, PyAny>, people: &Bound<'_, PyAny>) -> PyResult<Self> {
        let json = config.py().import("json")?;
        let config_json: String = json.call_method1("dumps", (config,))?.extract()?;
        let people_json: String = json.call_method1("dumps", (people,))?.extract()?;
        Self::new(&config_json, &people_json)
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    /// Return statistics after each completed step.
    fn step_series<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| series(&mut self.0, steps)))
    }

    /// Return [relative step, statistics] at each observation interval.
    fn step_sampled<'py>(
        &mut self,
        py: Python<'py>,
        steps: u32,
        interval: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        decoded(
            py,
            value(py.detach(|| sampled(&mut self.0, steps, interval)))?,
        )
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
}

#[pymodule]
fn abmseed(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<Schelling>()?;
    module.add_class::<Exchange>()?;
    module.add_class::<Market>()?;
    module.add_class::<ParameterGrid>()?;
    module.add_class::<OneAtATime>()?;
    module.add_class::<EventQueue>()?;
    module.add_class::<PeriodicGrid>()?;
    module.add_class::<Graph>()?;
    module.add_class::<DirectedGraph>()?;
    module.add_class::<PeriodicSpace2D>()?;
    module.add_class::<OnlineStatistics>()?;
    module.add_class::<Flock>()?;
    module.add_class::<Crowd>()?;
    module.add_function(wrap_pyfunction!(create_record, module)?)?;
    module.add_function(wrap_pyfunction!(replay_record, module)?)?;
    module.add_function(wrap_pyfunction!(create_envelope, module)?)?;
    module.add_function(wrap_pyfunction!(replay_envelope, module)?)?;
    module.add_function(wrap_pyfunction!(compare, module)?)?;
    module.add_function(wrap_pyfunction!(schelling_sweep, module)?)?;
    module.add_function(wrap_pyfunction!(self_check, module)?)?;
    module.add_function(wrap_pyfunction!(grid_search, module)?)?;
    module.add_function(wrap_pyfunction!(rank_grid, module)?)?;
    module.add_function(wrap_pyfunction!(bootstrap_mean, module)?)?;
    module.add_function(wrap_pyfunction!(random_draw, module)?)?;
    module.add_function(wrap_pyfunction!(random_sample, module)?)?;
    module.add_function(wrap_pyfunction!(random_draws, module)?)?;
    module.add_function(wrap_pyfunction!(random_samples, module)?)?;
    module.add_function(wrap_pyfunction!(error_metrics, module)?)?;
    module.add_function(wrap_pyfunction!(quantiles, module)?)?;
    module.add_function(wrap_pyfunction!(weighted_error_metrics, module)?)?;
    module.add_function(wrap_pyfunction!(paired_bootstrap, module)?)?;
    module.add_function(wrap_pyfunction!(paired_effect_size, module)?)?;
    module.add_function(wrap_pyfunction!(pearson_correlation, module)?)?;
    module.add_function(wrap_pyfunction!(exchange, module)?)?;
    module.add_function(wrap_pyfunction!(exchange_batch, module)?)?;
    module.add_function(wrap_pyfunction!(market, module)?)?;
    Ok(())
}
