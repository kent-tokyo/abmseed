//! Schelling segregation and threshold comparisons.
use super::{decoded, m, value};
use m::Model;
use pyo3::types::PyBytes;
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyclass(module = "abmseed")]
pub(super) struct Schelling(m::Schelling);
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
        crate::check_series(steps)?;
        decoded(py, py.detach(|| m::observed_json(&mut self.0, steps)))
    }

    /// Return [relative step, statistics] at each observation interval.
    fn step_sampled<'py>(
        &mut self,
        py: Python<'py>,
        steps: u32,
        interval: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        crate::check_series(steps / interval.max(1))?;
        decoded(
            py,
            value(py.detach(|| m::sampled_json(&mut self.0, steps, interval)))?,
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
pub(super) fn compare(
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
pub(super) fn schelling_sweep(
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
