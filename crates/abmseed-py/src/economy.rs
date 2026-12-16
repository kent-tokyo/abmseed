use super::{decoded, m, value};
use m::Model;
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyfunction]
pub(super) fn exchange(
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
pub(super) struct Exchange(m::Exchange);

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
pub(super) fn exchange_batch(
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
pub(super) fn market(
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
pub(super) struct Market(m::Market);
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
    /// Process every event at or before `time` and advance the clock to `time`.
    fn run_until<'py>(&mut self, py: Python<'py>, time: u64) -> PyResult<Bound<'py, PyAny>> {
        let stats = value(py.detach(|| self.0.run_until(time)))?;
        decoded(py, m::json(&stats))
    }
    /// Current simulation time.
    fn time(&self) -> u64 {
        self.0.time()
    }
}
