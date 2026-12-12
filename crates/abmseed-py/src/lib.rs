//! The GIL is only needed for conversion, not the actual simulation.
use abmseed_models as m;
use m::Model;
use pyo3::types::PyBytes;
use pyo3::{exceptions::PyValueError, prelude::*};
use std::collections::HashMap;
fn value<T>(r: Result<T, &'static str>) -> PyResult<T> {
    r.map_err(PyValueError::new_err)
}
fn decoded(py: Python<'_>, s: String) -> PyResult<Bound<'_, PyAny>> {
    py.import("json")?.call_method1("loads", (s,))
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
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
}

#[pymodule]
fn abmseed(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<Schelling>()?;
    module.add_class::<EventQueue>()?;
    module.add_class::<Flock>()?;
    module.add_class::<Crowd>()?;
    module.add_function(wrap_pyfunction!(create_record, module)?)?;
    module.add_function(wrap_pyfunction!(replay_record, module)?)?;
    module.add_function(wrap_pyfunction!(compare, module)?)?;
    module.add_function(wrap_pyfunction!(exchange, module)?)?;
    module.add_function(wrap_pyfunction!(market, module)?)?;
    Ok(())
}
