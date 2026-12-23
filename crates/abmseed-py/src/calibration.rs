//! Bindings for `abmseed-calibration` and the sample housing model.
//!
//! The public Python API lives in `abmseed.calibration` and
//! `abmseed.housing`; the functions here are private helpers that take and
//! return plain lists or JSON text.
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
use abmseed_housing as h;
use abmseed_market::scenario::Scenario;
use pyo3::types::PyAnyMethods;

type Space = Vec<(String, f64, f64)>;

fn space(parameters: Space) -> PyResult<c::ParameterSpace> {
    value(c::ParameterSpace::new(
        parameters
            .into_iter()
            .map(|(name, min, max)| c::Parameter::new(name, min, max))
            .collect(),
    ))
}

fn json_error(e: serde_json::Error) -> PyErr {
    PyValueError::new_err(e.to_string())
}

/// Run `f` without the GIL, on `threads` Rayon threads (`None` for the
/// global pool).
fn in_pool<T: Send>(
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
fn _sobol_design(parameters: Space, n: usize, seed: u64) -> PyResult<Design> {
    let space = space(parameters)?;
    check_points(n, space.len() + 2)?;
    let d = value(c::SobolDesign::new(&space, n, seed))?;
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

// Housing.

fn housing_config(config: Option<&str>) -> PyResult<h::HousingConfig> {
    let config = match config {
        None => h::HousingConfig::default(),
        Some(text) => serde_json::from_str(text).map_err(json_error)?,
    };
    value(config.validate())?;
    Ok(config)
}

fn scenario(text: Option<&str>) -> PyResult<Scenario> {
    let scenario = match text {
        None => Scenario::new("baseline"),
        Some(text) => serde_json::from_str(text).map_err(json_error)?,
    };
    value(scenario.validate())?;
    Ok(scenario)
}

/// The sample housing market. Use `abmseed.housing.HousingMarket`.
#[pyclass(module = "abmseed", name = "_HousingMarket", unsendable)]
struct HousingMarket(h::HousingMarket);

#[pymethods]
impl HousingMarket {
    #[new]
    #[pyo3(signature = (config, scenario_json, seed))]
    fn new(config: Option<&str>, scenario_json: Option<&str>, seed: u64) -> PyResult<Self> {
        Ok(Self(value(h::HousingMarket::new(
            housing_config(config)?,
            scenario(scenario_json)?,
            seed,
        ))?))
    }
    /// Advance `months` months; returns their observations as JSON.
    fn run(&mut self, py: Python<'_>, months: u64) -> PyResult<String> {
        value(h::calibration::check_horizon(
            self.0.tick().saturating_add(months),
        ))?;
        let start = self.0.observations().len();
        let model = &mut self.0;
        value(py.detach(|| model.run(months)))?;
        serde_json::to_string(&self.0.observations()[start..]).map_err(json_error)
    }
    fn observations(&self) -> PyResult<String> {
        serde_json::to_string(self.0.observations()).map_err(json_error)
    }
    fn config(&self) -> PyResult<String> {
        serde_json::to_string(self.0.config()).map_err(json_error)
    }
    #[getter]
    fn tick(&self) -> u64 {
        self.0.tick()
    }
    fn owners_in(&self, region: usize) -> PyResult<usize> {
        if region >= self.0.config().regions.len() {
            return Err(PyValueError::new_err("region out of range"));
        }
        Ok(self.0.owners_in(region))
    }
}

#[pyfunction]
fn _housing_default_config() -> PyResult<String> {
    serde_json::to_string(&h::HousingConfig::default()).map_err(json_error)
}

#[pyfunction]
fn _housing_default_space() -> Space {
    h::calibration::default_space()
        .parameters
        .into_iter()
        .map(|p| (p.name, p.min, p.max))
        .collect()
}

#[pyfunction]
#[pyo3(signature = (names, values, base=None))]
fn _housing_configure(
    names: Vec<String>,
    values: Vec<f64>,
    base: Option<&str>,
) -> PyResult<String> {
    let base = housing_config(base)?;
    let names: Vec<&str> = names.iter().map(String::as_str).collect();
    let config =
        h::calibration::configure(&base, &names, &values).map_err(PyValueError::new_err)?;
    serde_json::to_string(&config).map_err(json_error)
}

/// Mean per-period series over `seeds` as JSON `{name: {period: value}}`.
#[pyfunction]
#[pyo3(signature = (config, scenario_json, seeds, burn_in, months, count, threads=None))]
#[allow(clippy::too_many_arguments)]
fn _housing_simulate(
    py: Python<'_>,
    config: Option<&str>,
    scenario_json: Option<&str>,
    seeds: Vec<u64>,
    burn_in: u64,
    months: u64,
    count: u64,
    threads: Option<usize>,
) -> PyResult<String> {
    if months == 0 || count == 0 || seeds.is_empty() {
        return Err(PyValueError::new_err(
            "months, count, and seeds must be non-empty",
        ));
    }
    let (config, scenario) = (housing_config(config)?, scenario(scenario_json)?);
    let periods = h::calibration::Periods {
        burn_in,
        months,
        count,
    };
    let series = in_pool(py, threads, || {
        h::calibration::simulate(&config, &scenario, &seeds, periods)
    })?
    .map_err(PyValueError::new_err)?;
    serde_json::to_string(&series).map_err(json_error)
}

type ImportCounts = (usize, usize, usize, usize, usize);

/// MLIT transaction-price CSV → (target set JSON, import counts).
#[pyfunction]
#[pyo3(signature = (csv, regions, kind, typical_area_m2, start, columns=None))]
fn _housing_mlit_targets(
    csv: &str,
    regions: std::collections::BTreeMap<String, String>,
    kind: &str,
    typical_area_m2: f64,
    start: (u32, u32),
    columns: Option<[String; 5]>,
) -> PyResult<(String, ImportCounts)> {
    let d = h::calibration::mlit::DEFAULT_COLUMNS;
    let names = columns
        .unwrap_or_else(|| [d.kind, d.municipality, d.price, d.area, d.period].map(String::from));
    let columns = h::calibration::mlit::Columns {
        kind: &names[0],
        municipality: &names[1],
        price: &names[2],
        area: &names[3],
        period: &names[4],
    };
    let (targets, report) = h::calibration::mlit::price_index_targets(
        csv,
        &columns,
        kind,
        |m| regions.get(m).cloned(),
        typical_area_m2,
        start,
    )
    .map_err(PyValueError::new_err)?;
    Ok((
        serde_json::to_string(&targets).map_err(json_error)?,
        (
            report.rows,
            report.used,
            report.other_kind,
            report.unmapped_region,
            report.unparsed,
        ),
    ))
}

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<HousingMarket>()?;
    for f in [
        wrap_pyfunction!(_latin_hypercube, module)?,
        wrap_pyfunction!(_sobol_design, module)?,
        wrap_pyfunction!(_sobol_from_outputs, module)?,
        wrap_pyfunction!(_sobol, module)?,
        wrap_pyfunction!(_morris, module)?,
        wrap_pyfunction!(_abc_smc, module)?,
        wrap_pyfunction!(_calibrate, module)?,
        wrap_pyfunction!(_target_loss, module)?,
        wrap_pyfunction!(_targets_from_csv, module)?,
        wrap_pyfunction!(_targets_to_csv, module)?,
        wrap_pyfunction!(_housing_default_config, module)?,
        wrap_pyfunction!(_housing_default_space, module)?,
        wrap_pyfunction!(_housing_configure, module)?,
        wrap_pyfunction!(_housing_simulate, module)?,
        wrap_pyfunction!(_housing_mlit_targets, module)?,
    ] {
        module.add_function(f)?;
    }
    Ok(())
}
