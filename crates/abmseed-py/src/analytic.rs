//! Models with exact or well-known analytical results.
use super::{decoded, m, value};
use m::Model;
use pyo3::prelude::*;

/// One `#[pymethods]` block per class: shared stepping methods plus `$extra`.
macro_rules! stepping {
    ($name:ident { $($extra:tt)* }) => {
        #[pymethods]
        impl $name {
            $($extra)*
            fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
                decoded(py, py.detach(|| m::json(&self.0.run(steps))))
            }
            /// Return statistics after each completed step.
            fn step_series<'py>(
                &mut self,
                py: Python<'py>,
                steps: u32,
            ) -> PyResult<Bound<'py, PyAny>> {
                decoded(py, py.detach(|| m::observed_json(&mut self.0, steps)))
            }
            fn observe<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
                decoded(py, m::json(&self.0.observe()))
            }
        }
    };
}

/// Independent simple symmetric random walks on Z^d starting at the origin.
#[pyclass(module = "abmseed")]
pub(super) struct RandomWalk(m::RandomWalk);
stepping!(RandomWalk {
#[new]
fn new(walkers: u32, dimensions: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::RandomWalk::new(walkers, dimensions, seed))?))
}
/// Coordinates of every walker, `dimensions` values per walker.
fn positions(&self) -> Vec<i64> {
    self.0.positions().to_vec()
}});

/// Synchronous voter model on a periodic grid.
#[pyclass(module = "abmseed")]
pub(super) struct Voter(m::Voter);
stepping!(Voter {
#[new]
fn new(width: u32, height: u32, density: u8, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Voter::new(width, height, density, seed))?))
}
#[staticmethod]
fn from_opinions(width: u32, height: u32, opinions: Vec<u8>, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Voter::from_opinions(
        width, height, opinions, seed,
    ))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

/// Two-dimensional Ising model with checkerboard heat-bath sweeps.
#[pyclass(module = "abmseed")]
pub(super) struct Ising(m::Ising);
stepping!(Ising {
#[new]
fn new(width: u32, height: u32, temperature: f64, field: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Ising::new(
        width,
        height,
        temperature,
        field,
        seed,
    ))?))
}
#[staticmethod]
fn from_spins(
    width: u32,
    height: u32,
    spins: Vec<i8>,
    temperature: f64,
    field: f64,
    seed: u64,
) -> PyResult<Self> {
    Ok(Self(value(m::Ising::from_spins(
        width,
        height,
        spins,
        temperature,
        field,
        seed,
    ))?))
}
fn snapshot(&self) -> Vec<i8> {
    self.0.snapshot().to_vec()
}});

/// Site percolation opened one site at a time in a seeded random order.
#[pyclass(module = "abmseed")]
pub(super) struct Percolation(m::Percolation);
stepping!(Percolation {
#[new]
fn new(width: u32, height: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Percolation::new(width, height, seed))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot()
}
/// Smallest cell index in each site's cluster, or None for closed sites.
fn labels(&self) -> Vec<Option<u32>> {
    self.0.labels()
}});

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<RandomWalk>()?;
    module.add_class::<Voter>()?;
    module.add_class::<Ising>()?;
    module.add_class::<Percolation>()?;
    Ok(())
}
