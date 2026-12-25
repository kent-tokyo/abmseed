//! Bindings for the sample housing model.
//!
//! The public Python API lives in `abmseed.housing`; the functions here are
//! private helpers that take and return plain lists or JSON text.
use super::calibration::{Space, in_pool, json_error};
use super::value;
use abmseed_housing as h;
use abmseed_market::scenario::Scenario;
use pyo3::{exceptions::PyValueError, prelude::*};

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
