//! The GIL is only needed for conversion, not the actual simulation.
use abmseed_models as m;
use m::Model;
use pyo3::types::PyBytes;
use pyo3::{exceptions::PyValueError, prelude::*};
fn value<T>(r: Result<T, &'static str>) -> PyResult<T> {
    r.map_err(PyValueError::new_err)
}
fn decoded(py: Python<'_>, s: String) -> PyResult<Bound<'_, PyAny>> {
    py.import("json")?.call_method1("loads", (s,))
}

#[pyclass(module = "abmseed")]
struct Schelling(m::Schelling);
#[pymethods]
impl Schelling {
    #[new]
    fn new(width: u32, height: u32, density: u8, threshold: u8, seed: u64) -> PyResult<Self> {
        Ok(Self(value(m::Schelling::new(
            width, height, density, threshold, seed,
        ))?))
    }
    #[staticmethod]
    fn from_cells(
        width: u32,
        height: u32,
        cells: Vec<u8>,
        threshold: u8,
        seed: u64,
    ) -> PyResult<Self> {
        Ok(Self(value(m::Schelling::from_cells(
            width, height, cells, threshold, seed,
        ))?))
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, self.0.snapshot())
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    fn step_traced<'py>(&mut self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.step_traced())))
    }
    fn first_divergence<'py>(
        &self,
        py: Python<'py>,
        other_threshold: u8,
        steps: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        decoded(
            py,
            m::json(&value(
                py.detach(|| self.0.first_divergence(other_threshold, steps)),
            )?),
        )
    }
}
#[pyfunction]
fn compare(
    py: Python<'_>,
    width: u32,
    height: u32,
    density: u8,
    thresholds: [u8; 2],
    seeds: Vec<u64>,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    decoded(
        py,
        m::json(&value(py.detach(|| {
            m::compare(width, height, density, thresholds, &seeds, steps)
        }))?),
    )
}
#[pyfunction]
fn exchange(
    py: Python<'_>,
    population: u32,
    minimum: u64,
    seed: u64,
    steps: u32,
) -> PyResult<Bound<'_, PyAny>> {
    let mut e = value(m::Exchange::new(population, minimum, seed))?;
    decoded(py, m::json(&py.detach(|| e.run(steps))))
}
#[pyfunction]
fn market(
    py: Python<'_>,
    buyers: u32,
    stock: u32,
    seed: u64,
    events: u32,
) -> PyResult<Bound<'_, PyAny>> {
    decoded(
        py,
        m::json(&value(py.detach(|| {
            m::Market::new(buyers, stock, seed)?.run_events(events)
        }))?),
    )
}
#[pymodule]
fn abmseed(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<Schelling>()?;
    module.add_function(wrap_pyfunction!(compare, module)?)?;
    module.add_function(wrap_pyfunction!(exchange, module)?)?;
    module.add_function(wrap_pyfunction!(market, module)?)?;
    Ok(())
}
