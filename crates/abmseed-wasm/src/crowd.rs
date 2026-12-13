use abmseed_models as m;
use m::Model;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct Crowd(m::Crowd);
#[wasm_bindgen]
impl Crowd {
    #[wasm_bindgen(constructor)]
    pub fn new(config_json: &str, people_json: &str) -> Result<Self, String> {
        let config = serde_json::from_str(config_json).map_err(|err| err.to_string())?;
        let people = serde_json::from_str(people_json).map_err(|err| err.to_string())?;
        Ok(Self(m::Crowd::new(config, people)?))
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
}
