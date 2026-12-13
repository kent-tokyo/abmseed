use super::{decoded, m, value};
use pyo3::{exceptions::PyValueError, prelude::*};
use serde::de::DeserializeOwned;

fn parse_input<T: DeserializeOwned>(py: Python<'_>, value: &Bound<'_, PyAny>) -> PyResult<T> {
    let json: String = py
        .import("json")?
        .call_method1("dumps", (value,))?
        .extract()?;
    serde_json::from_str(&json).map_err(|error| PyValueError::new_err(error.to_string()))
}

#[pyfunction]
pub(super) fn create_record(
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
pub(super) fn replay_record<'py>(
    py: Python<'py>,
    record: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let record: m::ExperimentRecord = parse_input(py, record)?;
    let result = value(py.detach(|| record.replay()))?;
    decoded(py, m::json(&result))
}

/// Attach caller-supplied source provenance to an experiment record.
#[pyfunction]
pub(super) fn create_envelope<'py>(
    py: Python<'py>,
    record: &Bound<'py, PyAny>,
    revision: String,
    dirty: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let record: m::ExperimentRecord = parse_input(py, record)?;
    decoded(
        py,
        m::json(&value(m::ExperimentEnvelope::new(record, revision, dirty))?),
    )
}
