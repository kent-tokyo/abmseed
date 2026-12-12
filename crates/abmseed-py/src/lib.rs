//! The GIL is only needed for conversion, not the actual simulation.
use abmseed_models as m;
use m::Model;
use pyo3::types::PyBytes;
use pyo3::{exceptions::PyValueError, prelude::*};
fn value<T>(r: Result<T, &'static str>) -> PyResult<T> {
    r.map_err(PyValueError::new_err)
}
fn decoded(py: Python<'_>, s: String) -> PyResult<Bound<'_, PyAny>> {
    py.import("json")?.call_method1("loads", (s,))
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
    /// Row-major cell index for each stable agent ID.
    fn agent_positions(&self) -> Vec<u32> {
        self.0.agent_positions().to_vec()
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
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
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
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
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
}

#[pymodule]
fn abmseed(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<Schelling>()?;
    module.add_class::<Graph>()?;
    module.add_class::<DirectedGraph>()?;
    module.add_class::<Flock>()?;
    module.add_class::<Crowd>()?;
    module.add_function(wrap_pyfunction!(create_record, module)?)?;
    module.add_function(wrap_pyfunction!(replay_record, module)?)?;
    module.add_function(wrap_pyfunction!(compare, module)?)?;
    module.add_function(wrap_pyfunction!(exchange, module)?)?;
    module.add_function(wrap_pyfunction!(exchange_batch, module)?)?;
    module.add_function(wrap_pyfunction!(market, module)?)?;
    Ok(())
}
