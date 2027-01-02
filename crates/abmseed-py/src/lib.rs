//! The GIL is only needed for conversion, not the actual simulation.
#![forbid(unsafe_code)]

use abmseed_models as m;
use m::Model;
use pyo3::{
    exceptions::{PyRuntimeError, PyValueError},
    prelude::*,
};
use serde::{Serialize, de::DeserializeOwned};
fn value<T>(r: Result<T, &'static str>) -> PyResult<T> {
    r.map_err(PyValueError::new_err)
}
fn decoded(py: Python<'_>, s: String) -> PyResult<Bound<'_, PyAny>> {
    py.import("json")?.call_method1("loads", (s,))
}

fn to_json(value: &Bound<'_, PyAny>) -> PyResult<String> {
    value
        .py()
        .import("json")?
        .call_method1("dumps", (value,))?
        .extract()
}

fn parse_json<T: DeserializeOwned>(json: &str) -> PyResult<T> {
    serde_json::from_str(json).map_err(|error| PyValueError::new_err(error.to_string()))
}

/// Read a JSON-compatible Python object, such as a checkpoint, as `T`.
fn from_python<T: DeserializeOwned>(value: &Bound<'_, PyAny>) -> PyResult<T> {
    parse_json(&to_json(value)?)
}

/// Run `steps` steps without the GIL and return the final statistics.
fn step<'py, M>(py: Python<'py>, model: &mut M, steps: u32) -> PyResult<Bound<'py, PyAny>>
where
    M: Model + Send,
    M::Output: Serialize,
{
    decoded(py, py.detach(|| m::json(&model.run(steps))))
}

/// Statistics after each completed step.
fn step_series<'py, M>(py: Python<'py>, model: &mut M, steps: u32) -> PyResult<Bound<'py, PyAny>>
where
    M: Model + Send,
    M::Output: Serialize,
{
    check_series(steps)?;
    decoded(py, py.detach(|| m::observed_json(model, steps)))
}

/// `[relative step, statistics]` at each observation interval.
fn step_sampled<'py, M>(
    py: Python<'py>,
    model: &mut M,
    steps: u32,
    interval: u32,
) -> PyResult<Bound<'py, PyAny>>
where
    M: Model + Send,
    M::Output: Serialize,
{
    check_series(steps / interval.max(1))?;
    decoded(
        py,
        value(py.detach(|| m::sampled_json(model, steps, interval)))?,
    )
}

/// Largest list the bindings will build from one call. Larger requests would
/// exhaust memory and abort the interpreter instead of raising.
const MAX_SERIES: u32 = 10_000_000;

fn within(ok: bool, message: &'static str) -> PyResult<()> {
    ok.then_some(())
        .ok_or_else(|| PyValueError::new_err(message))
}

fn check_series(observations: u32) -> PyResult<()> {
    within(
        observations <= MAX_SERIES,
        "at most 10000000 observations per call",
    )
}

fn check_resamples(resamples: u32) -> PyResult<()> {
    within(resamples <= MAX_SERIES, "at most 10000000 resamples")
}

/// Verify a small deterministic simulation after installation.
#[pyfunction]
fn self_check(py: Python<'_>) -> PyResult<()> {
    let ok = py.detach(|| {
        let mut town = m::Schelling::from_cells(3, 3, vec![1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17)
            .map_err(PyRuntimeError::new_err)?;
        town.step();
        Ok::<_, PyErr>(
            town.snapshot() == [1, 0, 2, 2, 2, 2, 0, 1, 0]
                && town.agent_positions() == [0, 7, 2, 3, 4, 5]
                && town.observe().moves == 1,
        )
    })?;
    if !ok {
        return Err(PyRuntimeError::new_err(
            "abmseed installation self-check failed",
        ));
    }
    Ok(())
}

/// Lazily iterate the Cartesian product of numeric parameter axes.
#[pyclass(module = "abmseed")]
struct ParameterGrid(m::ParameterGrid<f64>);
#[pymethods]
impl ParameterGrid {
    #[new]
    fn new(axes: Vec<Vec<f64>>) -> Self {
        Self(m::ParameterGrid::new(axes))
    }
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }
    fn __next__(&mut self) -> Option<Vec<f64>> {
        self.0.next()
    }
}

mod parameters;
use parameters::{OneAtATime, grid_search, rank_grid};

mod analytic;
mod bulk;
mod bulk_more;
mod flock;
mod random;
mod regression;
mod schelling;
use flock::Flock;
use schelling::Schelling;
mod calibration;
mod events;
mod games;
mod housing;
mod measures;
use events::EventQueue;

mod spatial;
use spatial::{DirectedGraph, Graph, PeriodicGrid, PeriodicSpace2D};

mod statistics;
use statistics::{
    OnlineStatistics, error_metrics, mean_t_interval, paired_bootstrap, paired_effect_size,
    paired_t_interval, pearson_correlation, quantiles, weighted_error_metrics,
};

/// Estimate a percentile bootstrap interval for the mean of finite observations.
#[pyfunction]
fn bootstrap_mean(
    py: Python<'_>,
    values: Vec<f64>,
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> PyResult<Bound<'_, PyAny>> {
    check_resamples(resamples)?;
    let result = py
        .detach(|| m::bootstrap_mean_interval(&values, seed, confidence, resamples))
        .ok_or_else(|| {
            PyValueError::new_err("invalid observations, confidence, or resample count")
        })?;
    decoded(
        py,
        serde_json::json!({
            "mean": result.mean,
            "lower": result.lower,
            "upper": result.upper,
            "observations": result.observations,
            "confidence": result.confidence,
            "resamples": result.resamples,
            "seed": seed.to_string(),
        })
        .to_string(),
    )
}
mod economy;
use economy::{Exchange, Market, exchange, exchange_batch, market};

mod records;
use records::{create_envelope, create_record, replay_record};

/// Replay an envelope after validating its format and source revision syntax.
#[pyfunction]
fn replay_envelope<'py>(
    py: Python<'py>,
    envelope: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let envelope: m::ExperimentEnvelope = from_python(envelope)?;
    let result = value(py.detach(|| envelope.replay()))?;
    decoded(py, m::json(&result))
}
mod crowd;
use crowd::Crowd;

#[pymodule]
fn abmseed(module: &Bound<'_, PyModule>) -> PyResult<()> {
    games::register(module)?;
    calibration::register(module)?;
    regression::register(module)?;
    housing::register(module)?;
    measures::register(module)?;
    analytic::register(module)?;
    bulk::register(module)?;
    bulk_more::register(module)?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<Schelling>()?;
    module.add_class::<Exchange>()?;
    module.add_class::<Market>()?;
    module.add_class::<ParameterGrid>()?;
    module.add_class::<OneAtATime>()?;
    module.add_class::<EventQueue>()?;
    module.add_class::<PeriodicGrid>()?;
    module.add_class::<Graph>()?;
    module.add_class::<DirectedGraph>()?;
    module.add_class::<PeriodicSpace2D>()?;
    module.add_class::<OnlineStatistics>()?;
    module.add_class::<Flock>()?;
    module.add_class::<Crowd>()?;
    module.add_function(wrap_pyfunction!(create_record, module)?)?;
    module.add_function(wrap_pyfunction!(replay_record, module)?)?;
    module.add_function(wrap_pyfunction!(create_envelope, module)?)?;
    module.add_function(wrap_pyfunction!(replay_envelope, module)?)?;
    module.add_function(wrap_pyfunction!(schelling::compare, module)?)?;
    module.add_function(wrap_pyfunction!(schelling::schelling_sweep, module)?)?;
    module.add_function(wrap_pyfunction!(self_check, module)?)?;
    module.add_function(wrap_pyfunction!(grid_search, module)?)?;
    module.add_function(wrap_pyfunction!(rank_grid, module)?)?;
    module.add_function(wrap_pyfunction!(bootstrap_mean, module)?)?;
    module.add_function(wrap_pyfunction!(random::random_draw, module)?)?;
    module.add_function(wrap_pyfunction!(random::random_sample, module)?)?;
    module.add_function(wrap_pyfunction!(random::random_draws, module)?)?;
    module.add_function(wrap_pyfunction!(random::random_samples, module)?)?;
    module.add_function(wrap_pyfunction!(error_metrics, module)?)?;
    module.add_function(wrap_pyfunction!(quantiles, module)?)?;
    module.add_function(wrap_pyfunction!(weighted_error_metrics, module)?)?;
    module.add_function(wrap_pyfunction!(paired_bootstrap, module)?)?;
    module.add_function(wrap_pyfunction!(mean_t_interval, module)?)?;
    module.add_function(wrap_pyfunction!(paired_t_interval, module)?)?;
    module.add_function(wrap_pyfunction!(paired_effect_size, module)?)?;
    module.add_function(wrap_pyfunction!(pearson_correlation, module)?)?;
    module.add_function(wrap_pyfunction!(exchange, module)?)?;
    module.add_function(wrap_pyfunction!(exchange_batch, module)?)?;
    module.add_function(wrap_pyfunction!(market, module)?)?;
    Ok(())
}
