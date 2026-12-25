use super::{decoded, m, value};
use pyo3::{exceptions::PyValueError, prelude::*};

/// Incrementally compute the mean and variance of finite observations.
#[pyclass(module = "abmseed")]
pub(super) struct OnlineStatistics(m::OnlineStatistics);

#[pymethods]
impl OnlineStatistics {
    #[new]
    fn new() -> Self {
        Self(m::OnlineStatistics::new())
    }
    fn push(&mut self, observation: f64) -> PyResult<()> {
        value(self.0.push(observation))
    }
    #[getter]
    fn count(&self) -> u64 {
        self.0.count()
    }
    #[getter]
    fn mean(&self) -> Option<f64> {
        self.0.mean()
    }
    #[getter]
    fn population_variance(&self) -> Option<f64> {
        self.0.population_variance()
    }
    #[getter]
    fn sample_variance(&self) -> Option<f64> {
        self.0.sample_variance()
    }
}

/// Compare paired simulated and observed values using bias, MAE, and RMSE.
#[pyfunction]
pub(super) fn error_metrics(
    py: Python<'_>,
    simulated: Vec<f64>,
    observed: Vec<f64>,
) -> PyResult<Bound<'_, PyAny>> {
    let result = value(py.detach(|| m::error_metrics(&simulated, &observed)))?;
    decoded(
        py,
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Bootstrap matched treatment-minus-baseline differences.
#[pyfunction]
pub(super) fn paired_bootstrap(
    py: Python<'_>,
    baseline: Vec<f64>,
    treatment: Vec<f64>,
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> PyResult<Bound<'_, PyAny>> {
    crate::check_resamples(resamples)?;
    let result = py
        .detach(|| m::paired_bootstrap_interval(&baseline, &treatment, seed, confidence, resamples))
        .ok_or_else(|| {
            PyValueError::new_err("invalid paired observations or bootstrap settings")
        })?;
    decoded(
        py,
        serde_json::json!({"mean": result.mean, "lower": result.lower, "upper": result.upper,
        "observations": result.observations, "confidence": result.confidence,
        "resamples": result.resamples, "seed": seed.to_string()})
        .to_string(),
    )
}

/// Student t interval for the mean of finite observations.
#[pyfunction]
pub(super) fn mean_t_interval(
    py: Python<'_>,
    values: Vec<f64>,
    confidence: f64,
) -> PyResult<Bound<'_, PyAny>> {
    let result = py.detach(|| m::mean_t_interval(&values, confidence));
    t_interval(py, result)
}

/// Student t interval for matched treatment-minus-baseline differences.
#[pyfunction]
pub(super) fn paired_t_interval(
    py: Python<'_>,
    baseline: Vec<f64>,
    treatment: Vec<f64>,
    confidence: f64,
) -> PyResult<Bound<'_, PyAny>> {
    let result = py.detach(|| m::paired_t_interval(&baseline, &treatment, confidence));
    t_interval(py, result)
}

fn t_interval(py: Python<'_>, result: Option<m::TInterval>) -> PyResult<Bound<'_, PyAny>> {
    let r = result.ok_or_else(|| {
        PyValueError::new_err("need at least two finite observations and 0 < confidence < 1")
    })?;
    decoded(
        py,
        serde_json::json!({"mean": r.mean, "lower": r.lower, "upper": r.upper,
        "standard_error": r.standard_error, "observations": r.observations,
        "confidence": r.confidence})
        .to_string(),
    )
}

/// Compute Cohen's dz for matched treatment-minus-baseline differences.
#[pyfunction]
pub(super) fn paired_effect_size(
    py: Python<'_>,
    baseline: Vec<f64>,
    treatment: Vec<f64>,
) -> PyResult<Bound<'_, PyAny>> {
    let result = py
        .detach(|| m::paired_effect_size(&baseline, &treatment))
        .ok_or_else(|| PyValueError::new_err("invalid pairs or zero variance"))?;
    decoded(
        py,
        serde_json::json!({"observations": result.observations,
        "mean_difference": result.mean_difference, "sample_stddev": result.sample_stddev,
        "cohen_dz": result.cohen_dz})
        .to_string(),
    )
}

/// Compare paired observations using weighted bias, MAE, and RMSE.
#[pyfunction]
pub(super) fn weighted_error_metrics(
    py: Python<'_>,
    simulated: Vec<f64>,
    observed: Vec<f64>,
    weights: Vec<f64>,
) -> PyResult<Bound<'_, PyAny>> {
    let result = value(py.detach(|| m::weighted_error_metrics(&simulated, &observed, &weights)))?;
    decoded(
        py,
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Sample quantiles using linear interpolation at rank p * (n - 1).
#[pyfunction]
pub(super) fn quantiles(
    py: Python<'_>,
    values: Vec<f64>,
    probabilities: Vec<f64>,
) -> PyResult<Vec<f64>> {
    value(py.detach(|| m::quantiles(&values, &probabilities)))
}

/// Compute Pearson correlation of two matched finite series.
#[pyfunction]
pub(super) fn pearson_correlation(
    py: Python<'_>,
    left: Vec<f64>,
    right: Vec<f64>,
) -> PyResult<f64> {
    py.detach(|| m::pearson_correlation(&left, &right))
        .ok_or_else(|| PyValueError::new_err("invalid or constant paired series"))
}
