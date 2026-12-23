//! Flocking boids.
use super::{decoded, m, value};
use m::Model;
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyclass(module = "abmseed")]
pub(super) struct Flock(m::Flock);
#[pymethods]
impl Flock {
    #[new]
    fn new(
        width: f64,
        height: f64,
        radius: f64,
        separation: f64,
        speed: f64,
        dt: f64,
        boids: Vec<(f64, f64, f64, f64)>,
    ) -> PyResult<Self> {
        let config = m::FlockConfig {
            width,
            height,
            radius,
            separation,
            speed,
            dt,
        };
        let boids = boids
            .into_iter()
            .map(|(x, y, vx, vy)| m::Boid { x, y, vx, vy })
            .collect();
        Ok(Self(value(m::Flock::new(config, boids))?))
    }
    fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, py.detach(|| m::json(&self.0.run(steps))))
    }
    /// Return statistics after each completed step.
    fn step_series<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
        crate::check_series(steps)?;
        decoded(py, py.detach(|| m::observed_json(&mut self.0, steps)))
    }

    /// Return [relative step, statistics] at each observation interval.
    fn step_sampled<'py>(
        &mut self,
        py: Python<'py>,
        steps: u32,
        interval: u32,
    ) -> PyResult<Bound<'py, PyAny>> {
        crate::check_series(steps / interval.max(1))?;
        decoded(
            py,
            value(py.detach(|| m::sampled_json(&mut self.0, steps, interval)))?,
        )
    }
    fn snapshot<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.snapshot()))
    }
    /// Return a JSON-serializable checkpoint.
    fn checkpoint<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        decoded(py, m::json(&self.0.checkpoint()))
    }
    /// Restore a checkpoint created by the same engine version.
    #[staticmethod]
    fn from_checkpoint(checkpoint: &Bound<'_, PyAny>) -> PyResult<Self> {
        let json: String = checkpoint
            .py()
            .import("json")?
            .call_method1("dumps", (checkpoint,))?
            .extract()?;
        let checkpoint: m::FlockCheckpoint = serde_json::from_str(&json)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Self(value(m::Flock::from_checkpoint(checkpoint))?))
    }
    /// Change the cohesion, alignment and separation weights.
    fn set_weights(&mut self, cohesion: f64, alignment: f64, separation: f64) -> PyResult<()> {
        value(self.0.set_weights(m::FlockWeights {
            cohesion,
            alignment,
            separation,
        }))
    }
    fn neighbors(&self, id: usize) -> PyResult<Vec<usize>> {
        self.0
            .neighbors(id)
            .ok_or_else(|| PyValueError::new_err("invalid boid id"))
    }
}
