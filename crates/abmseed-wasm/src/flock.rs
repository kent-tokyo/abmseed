//! Flocking boids.
use super::m;
use m::Model;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct Flock(m::Flock);
#[wasm_bindgen]
impl Flock {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: f64,
        height: f64,
        radius: f64,
        separation: f64,
        speed: f64,
        dt: f64,
        boids: Vec<f64>,
    ) -> Result<Self, String> {
        if !boids.len().is_multiple_of(4) {
            return Err("boids require x,y,vx,vy".into());
        }
        let config = m::FlockConfig {
            width,
            height,
            radius,
            separation,
            speed,
            dt,
        };
        let boids = boids
            .as_chunks::<4>()
            .0
            .iter()
            .map(|b| m::Boid {
                x: b[0],
                y: b[1],
                vx: b[2],
                vy: b[3],
            })
            .collect();
        Ok(Self(m::Flock::new(config, boids)?))
    }
    pub fn step(&mut self, steps: u32) -> String {
        m::json(&self.0.run(steps))
    }
    /// JSON statistics after each completed step.
    pub fn step_series(&mut self, steps: u32) -> String {
        m::observed_json(&mut self.0, steps)
    }

    /// Return JSON pairs of relative step and statistics at each interval.
    pub fn step_sampled(&mut self, steps: u32, interval: u32) -> Result<String, String> {
        m::sampled_json(&mut self.0, steps, interval).map_err(String::from)
    }
    pub fn snapshot(&self) -> String {
        m::json(&self.0.snapshot())
    }
    /// Serialize the current flock state as JSON.
    pub fn checkpoint(&self) -> String {
        m::json(&self.0.checkpoint())
    }
    /// Restore a checkpoint created by the same engine version.
    pub fn from_checkpoint(checkpoint: &str) -> Result<Flock, String> {
        let checkpoint: m::FlockCheckpoint =
            serde_json::from_str(checkpoint).map_err(|error| error.to_string())?;
        Ok(Self(m::Flock::from_checkpoint(checkpoint)?))
    }
    /// Change the cohesion, alignment and separation weights.
    pub fn set_weights(
        &mut self,
        cohesion: f64,
        alignment: f64,
        separation: f64,
    ) -> Result<(), String> {
        Ok(self.0.set_weights(m::FlockWeights {
            cohesion,
            alignment,
            separation,
        })?)
    }
    pub fn neighbors(&self, id: usize) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .neighbors(id)
            .ok_or("invalid boid id")?
            .into_iter()
            .map(|v| v as u32)
            .collect())
    }
}
