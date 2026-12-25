//! Bindings for `abmseed-calibration`.
//!
//! The public Python API lives in `abmseed.calibration`; the functions here
//! are private helpers that take and return plain lists or JSON text.
//!
//! Python models are called from Rayon workers. The calling thread releases
//! the GIL while the design runs and every evaluation attaches to it, so a
//! model that itself calls abmseed (which releases the GIL) runs in
//! parallel. Results are returned in design order, so they do not depend on
//! the number of threads. The first Python exception stops the run and is
//! raised again.
use std::sync::Mutex;

use super::*;
use abmseed_calibration as c;
use pyo3::types::PyAnyMethods;

pub(super) type Space = Vec<(String, f64, f64)>;

fn space(parameters: Space) -> PyResult<c::ParameterSpace> {
    value(c::ParameterSpace::new(
        parameters
            .into_iter()
            .map(|(name, min, max)| c::Parameter::new(name, min, max))
            .collect(),
    ))
}

pub(super) fn json_error(e: serde_json::Error) -> PyErr {
    PyValueError::new_err(e.to_string())
}

/// Run `f` without the GIL, on `threads` Rayon threads (`None` for the
/// global pool).
pub(super) fn in_pool<T: Send>(
    py: Python<'_>,
    threads: Option<usize>,
    f: impl FnOnce() -> T + Send,
) -> PyResult<T> {
    match threads {
        None => Ok(py.detach(f)),
        Some(0) => Err(PyValueError::new_err("threads must be at least 1")),
        Some(n) if n > MAX_THREADS => Err(PyValueError::new_err("threads must be at most 1024")),
        Some(n) => {
            let pool = rayon::ThreadPoolBuilder::new()
                .num_threads(n)
                .build()
                .map_err(|e| PyRuntimeError::new_err(e.to_string()))?;
            Ok(py.detach(|| pool.install(f)))
        }
    }
}

/// Calls a Python model from worker threads and keeps its first error.
struct Callback {
    model: Py<PyAny>,
    error: Mutex<Option<PyErr>>,
}

impl Callback {
    fn new(model: Py<PyAny>) -> Self {
        Self {
            model,
            error: Mutex::new(None),
        }
    }

    fn failed(&self) -> bool {
        self.error.lock().map_or(true, |e| e.is_some())
    }

    fn keep(&self, error: PyErr) {
        if let Ok(mut slot) = self.error.lock() {
            slot.get_or_insert(error);
        }
    }

    /// Call the model with `args`; a failure is remembered and returns `None`.
    fn call<T, A: for<'py> pyo3::call::PyCallArgs<'py>>(
        &self,
        args: A,
        convert: impl for<'py> FnOnce(&Bound<'py, PyAny>) -> PyResult<T>,
    ) -> Option<T> {
        if self.failed() {
            return None;
        }
        Python::attach(|py| {
            match self
                .model
                .bind(py)
                .call1(args)
                .and_then(|out| convert(&out))
            {
                Ok(v) => Some(v),
                Err(e) => {
                    self.keep(e);
                    None
                }
            }
        })
    }

    /// The model's outputs as floats; a scalar counts as one output.
    fn outputs(&self, values: &[f64], seed: Option<u64>) -> Vec<f64> {
        let convert = |out: &Bound<'_, PyAny>| -> PyResult<Vec<f64>> {
            if let Ok(x) = out.extract::<f64>() {
                return Ok(vec![x]);
            }
            out.try_iter()?.map(|v| v?.extract::<f64>()).collect()
        };
        match seed {
            None => self.call((values.to_vec(),), convert),
            Some(seed) => self.call((values.to_vec(), seed), convert),
        }
        .unwrap_or_default()
    }

    fn finish<T>(self, result: Result<T, &'static str>) -> PyResult<T> {
        if let Some(error) = self.error.into_inner().ok().flatten() {
            return Err(error);
        }
        value(result)
    }
}

/// Limits that keep one call from exhausting memory, which would abort the
/// interpreter instead of raising.
const MAX_POINTS: usize = 10_000_000;
const MAX_BOOTSTRAP_DRAWS: usize = 50_000_000;
const MAX_RESAMPLES: usize = 1_000_000;
const MAX_THREADS: usize = 1024;

fn check_points(n: usize, per_point: usize) -> PyResult<()> {
    crate::within(
        n.checked_mul(per_point.max(1))
            .is_some_and(|total| total <= MAX_POINTS),
        "design is too large (at most 10000000 points or values)",
    )
}

fn check_resamples(resamples: usize, n: usize) -> PyResult<()> {
    crate::within(
        resamples <= MAX_RESAMPLES
            && resamples
                .checked_mul(n)
                .is_some_and(|draws| draws <= MAX_BOOTSTRAP_DRAWS),
        "too many bootstrap resamples (resamples * n at most 50000000)",
    )
}

#[pyfunction]
fn _latin_hypercube(parameters: Space, n: usize, seed: u64) -> PyResult<Vec<Vec<f64>>> {
    let space = space(parameters)?;
    check_points(n, space.len())?;
    Ok(space.latin_hypercube(n, seed))
}

type Design = (Vec<Vec<f64>>, Vec<Vec<f64>>, Vec<Vec<Vec<f64>>>);

#[pyfunction]
#[pyo3(signature = (parameters, n, seed, quasi=false))]
fn _sobol_design(parameters: Space, n: usize, seed: u64, quasi: bool) -> PyResult<Design> {
    let space = space(parameters)?;
    check_points(n, space.len() + 2)?;
    let d = value(if quasi {
        c::SobolDesign::quasi_random(&space, n, seed)
    } else {
        c::SobolDesign::new(&space, n, seed)
    })?;
    Ok((d.a, d.b, d.ab))
}

type SobolRow = (String, usize, f64, f64, (f64, f64), (f64, f64));

fn sobol_rows(indices: Vec<c::SobolIndex>) -> Vec<SobolRow> {
    indices
        .into_iter()
        .map(|s| {
            (
                s.parameter,
                s.output,
                s.first,
                s.total,
                s.first_interval,
                s.total_interval,
            )
        })
        .collect()
}

#[pyfunction]
fn _sobol_from_outputs(
    py: Python<'_>,
    parameters: Space,
    f_a: Vec<Vec<f64>>,
    f_b: Vec<Vec<f64>>,
    f_ab: Vec<Vec<Vec<f64>>>,
    resamples: usize,
    seed: u64,
) -> PyResult<Vec<SobolRow>> {
    let space = space(parameters)?;
    check_resamples(resamples, f_a.len())?;
    let indices =
        value(py.detach(|| c::sobol_from_outputs(&space, &f_a, &f_b, &f_ab, resamples, seed)))?;
    Ok(sobol_rows(indices))
}

#[pyfunction]
#[pyo3(signature = (parameters, model, n, resamples, seed, threads=None))]
fn _sobol(
    py: Python<'_>,
    parameters: Space,
    model: Py<PyAny>,
    n: usize,
    resamples: usize,
    seed: u64,
    threads: Option<usize>,
) -> PyResult<Vec<SobolRow>> {
    let space = space(parameters)?;
    check_points(n, space.len() + 2)?;
    check_resamples(resamples, n)?;
    let callback = Callback::new(model);
    let result = in_pool(py, threads, || {
        c::sobol(&space, n, resamples, seed, |v| callback.outputs(v, None))
    })?;
    Ok(sobol_rows(callback.finish(result)?))
}

type MorrisRow = (String, usize, f64, f64, f64);

#[pyfunction]
#[pyo3(signature = (parameters, model, trajectories, levels, seed, threads=None))]
fn _morris(
    py: Python<'_>,
    parameters: Space,
    model: Py<PyAny>,
    trajectories: usize,
    levels: u32,
    seed: u64,
    threads: Option<usize>,
) -> PyResult<Vec<MorrisRow>> {
    let space = space(parameters)?;
    check_points(trajectories, space.len() + 1)?;
    let callback = Callback::new(model);
    let result = in_pool(py, threads, || {
        c::morris(&space, trajectories, levels, seed, |v| {
            callback.outputs(v, None)
        })
    })?;
    Ok(callback
        .finish(result)?
        .into_iter()
        .map(|e| (e.parameter, e.output, e.mu, e.mu_star, e.sigma))
        .collect())
}

#[pyfunction]
#[pyo3(signature = (parameters, model, n, replicates, seed, threads=None))]
fn _sobol_quasi(
    py: Python<'_>,
    parameters: Space,
    model: Py<PyAny>,
    n: usize,
    replicates: usize,
    seed: u64,
    threads: Option<usize>,
) -> PyResult<Vec<SobolRow>> {
    let space = space(parameters)?;
    check_points(n, replicates.saturating_mul(space.len() + 2))?;
    let callback = Callback::new(model);
    let result = in_pool(py, threads, || {
        c::sobol_quasi(&space, n, replicates, seed, |v| callback.outputs(v, None))
    })?;
    Ok(sobol_rows(callback.finish(result)?))
}

/// Returns the result as JSON (generations of weighted particles).
#[pyfunction]
#[pyo3(signature = (parameters, model, observed, scale, options, threads=None))]
fn _abc_smc(
    py: Python<'_>,
    parameters: Space,
    model: Py<PyAny>,
    observed: Vec<f64>,
    scale: Vec<f64>,
    options: &str,
    threads: Option<usize>,
) -> PyResult<String> {
    let space = space(parameters)?;
    let options: c::AbcOptions = serde_json::from_str(options).map_err(json_error)?;
    check_points(options.particles, space.len() + observed.len())?;
    crate::within(options.generations <= 10_000, "at most 10000 generations")?;
    let callback = Callback::new(model);
    let result = in_pool(py, threads, || {
        c::abc_smc(&space, &observed, &scale, &options, |v, seed| {
            callback.outputs(v, Some(seed))
        })
    })?;
    serde_json::to_string(&callback.finish(result)?).map_err(json_error)
}

/// Regression adjustment of one generation (JSON in, JSON out).
#[pyfunction]
fn _abc_adjust(
    py: Python<'_>,
    parameters: Space,
    generation: &str,
    observed: Vec<f64>,
    scale: Vec<f64>,
) -> PyResult<String> {
    let space = space(parameters)?;
    let generation: c::AbcGeneration = serde_json::from_str(generation).map_err(json_error)?;
    check_points(generation.particles.len(), space.len() + observed.len())?;
    let adjusted = value(py.detach(|| generation.regression_adjusted(&space, &observed, &scale)))?;
    serde_json::to_string(&adjusted).map_err(json_error)
}

/// Returns the result as JSON (best point and every evaluation).
#[pyfunction]
#[pyo3(signature = (parameters, objective, options, threads=None))]
fn _calibrate(
    py: Python<'_>,
    parameters: Space,
    objective: Py<PyAny>,
    options: &str,
    threads: Option<usize>,
) -> PyResult<String> {
    let space = space(parameters)?;
    let options: c::CalibrationOptions = serde_json::from_str(options).map_err(json_error)?;
    check_points(options.initial_points, space.len())?;
    crate::within(
        options.refinement_rounds <= 10_000,
        "at most 10000 refinement rounds",
    )?;
    let callback = Callback::new(objective);
    let result = in_pool(py, threads, || {
        c::calibrate(&space, options, |v| {
            callback
                .call((v.to_vec(),), |out| out.extract::<f64>())
                .unwrap_or(f64::NAN)
        })
    })?;
    serde_json::to_string(&callback.finish(result)?).map_err(json_error)
}

/// Loss of simulated series (JSON `{name: {period: value}}`) against a
/// target set (JSON); returns the loss report as JSON.
#[pyfunction]
fn _target_loss(targets: &str, simulated: &str) -> PyResult<String> {
    let targets: c::TargetSet = serde_json::from_str(targets).map_err(json_error)?;
    value(targets.validate())?;
    let simulated: c::Simulated = serde_json::from_str(simulated).map_err(json_error)?;
    let report = targets.loss(&simulated).map_err(PyValueError::new_err)?;
    serde_json::to_string(&report).map_err(json_error)
}

#[pyfunction]
fn _targets_from_csv(text: &str) -> PyResult<String> {
    let targets = c::TargetSet::from_csv(text).map_err(PyValueError::new_err)?;
    serde_json::to_string(&targets).map_err(json_error)
}

#[pyfunction]
fn _targets_to_csv(targets: &str) -> PyResult<String> {
    let targets: c::TargetSet = serde_json::from_str(targets).map_err(json_error)?;
    Ok(targets.to_csv())
}

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    for f in [
        wrap_pyfunction!(_latin_hypercube, module)?,
        wrap_pyfunction!(_sobol_design, module)?,
        wrap_pyfunction!(_sobol_from_outputs, module)?,
        wrap_pyfunction!(_sobol, module)?,
        wrap_pyfunction!(_sobol_quasi, module)?,
        wrap_pyfunction!(_morris, module)?,
        wrap_pyfunction!(_abc_smc, module)?,
        wrap_pyfunction!(_abc_adjust, module)?,
        wrap_pyfunction!(_calibrate, module)?,
        wrap_pyfunction!(_target_loss, module)?,
        wrap_pyfunction!(_targets_from_csv, module)?,
        wrap_pyfunction!(_targets_to_csv, module)?,
    ] {
        module.add_function(f)?;
    }
    Ok(())
}
