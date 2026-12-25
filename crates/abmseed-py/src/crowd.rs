use super::{decoded, m, value};
use pyo3::prelude::*;

#[pyclass(module = "abmseed")]
pub(super) struct Crowd(m::Crowd);
#[pymethods]
impl Crowd {
    #[new]
    fn new(config_json: &str, people_json: &str) -> PyResult<Self> {
        let config = super::parse_json(config_json)?;
        let people = super::parse_json(people_json)?;
        Ok(Self(value(m::Crowd::new(config, people))?))
    }
    /// Create a crowd from Python dictionaries and lists.
    #[staticmethod]
    fn from_data(config: &Bound<'_, PyAny>, people: &Bound<'_, PyAny>) -> PyResult<Self> {
        Self::new(&super::to_json(config)?, &super::to_json(people)?)
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        super::step(py, &mut self.0, steps)
    }
    /// Return statistics after each completed step.
    fn step_series<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        super::step_series(py, &mut self.0, steps)
    }

    /// Return [relative step, statistics] at each observation interval.
    fn step_sampled<'py>(
        &mut self,
        py: Python<'py>,
        steps: u32,
        interval: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        super::step_sampled(py, &mut self.0, steps, interval)
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
}
