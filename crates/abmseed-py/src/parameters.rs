use super::{decoded, m, value};
use pyo3::{
    exceptions::{PyOverflowError, PyValueError},
    prelude::*,
};

/// Lazily vary one numeric parameter at a time around a baseline.
#[pyclass(module = "abmseed")]
pub(super) struct OneAtATime(m::OneAtATime<f64>);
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
pub(super) fn grid_search<'py>(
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
pub(super) fn rank_grid<'py>(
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
