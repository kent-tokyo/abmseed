use super::{decoded, m, value};
use m::Model;
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyclass(module = "abmseed")]
pub(super) struct Crowd(m::Crowd);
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
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
}
