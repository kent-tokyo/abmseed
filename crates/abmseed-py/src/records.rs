use super::{decoded, m, value};
use pyo3::prelude::*;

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
    let record: m::ExperimentRecord = super::from_python(record)?;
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
    let record: m::ExperimentRecord = super::from_python(record)?;
    decoded(
        py,
        m::json(&value(m::ExperimentEnvelope::new(record, revision, dirty))?),
    )
}
