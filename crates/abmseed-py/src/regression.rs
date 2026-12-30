//! Private helpers behind `abmseed.regression`; designs are built in Python.
use super::*;
use abmseed_calibration as c;

fn text<T: Serialize>(result: Result<T, String>) -> PyResult<String> {
    let result = result.map_err(PyValueError::new_err)?;
    serde_json::to_string(&result).map_err(calibration::json_error)
}

#[pyfunction]
fn _regression_fit(
    py: Python<'_>,
    columns: Vec<Vec<f64>>,
    outcome: Vec<f64>,
    binary: bool,
    options: &str,
) -> PyResult<String> {
    let options: c::RegressionOptions = parse_json(options)?;
    let fit = if binary { c::logit } else { c::ols };
    text(py.detach(|| fit(&columns, &outcome, &options)))
}

#[pyfunction]
#[pyo3(signature = (coefficients, covariance, tested, df2=None))]
fn _regression_wald(
    coefficients: Vec<f64>,
    covariance: Vec<Vec<f64>>,
    tested: Vec<usize>,
    df2: Option<f64>,
) -> PyResult<String> {
    text(c::wald_test(&coefficients, &covariance, &tested, df2))
}

#[pyfunction]
#[pyo3(signature = (confidence, df=None))]
fn _regression_critical(confidence: f64, df: Option<f64>) -> PyResult<f64> {
    c::critical_value(confidence, df)
        .ok_or_else(|| PyValueError::new_err("confidence must be between 0 and 1"))
}

#[pyfunction]
fn _regression_partial(
    py: Python<'_>,
    left: Vec<f64>,
    right: Vec<f64>,
    controls: Vec<Vec<f64>>,
    rank: bool,
) -> PyResult<String> {
    text(py.detach(|| c::partial_correlation(&left, &right, &controls, rank)))
}

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    for f in [
        wrap_pyfunction!(_regression_fit, module)?,
        wrap_pyfunction!(_regression_wald, module)?,
        wrap_pyfunction!(_regression_critical, module)?,
        wrap_pyfunction!(_regression_partial, module)?,
    ] {
        module.add_function(f)?;
    }
    Ok(())
}
