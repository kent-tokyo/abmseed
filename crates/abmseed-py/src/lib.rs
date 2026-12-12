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
    module.add_class::<Flock>()?;
    module.add_class::<Crowd>()?;
    module.add_function(wrap_pyfunction!(create_record, module)?)?;
    module.add_function(wrap_pyfunction!(replay_record, module)?)?;
    module.add_function(wrap_pyfunction!(compare, module)?)?;
    module.add_function(wrap_pyfunction!(random_draw, module)?)?;
    module.add_function(wrap_pyfunction!(random_sample, module)?)?;
    module.add_function(wrap_pyfunction!(random_draws, module)?)?;
    module.add_function(wrap_pyfunction!(random_samples, module)?)?;
    module.add_function(wrap_pyfunction!(exchange, module)?)?;
    module.add_function(wrap_pyfunction!(exchange_batch, module)?)?;
    module.add_function(wrap_pyfunction!(market, module)?)?;
    Ok(())
}
