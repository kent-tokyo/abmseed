use abmseed_models as m;
use m::Model;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn exchange(population: u32, minimum: u64, seed: u64, steps: u32) -> Result<String, String> {
    crate::fits(population.into())?;
    Ok(m::json(
        &m::Exchange::new(population, minimum, seed)?.run(steps),
    ))
}

#[wasm_bindgen]
pub struct Exchange(m::Exchange);

#[wasm_bindgen]
impl Exchange {
    #[wasm_bindgen(constructor)]
    pub fn new(population: u32, minimum: u64, seed: u64) -> Result<Exchange, String> {
        crate::fits(population.into())?;
        Ok(Self(m::Exchange::new(population, minimum, seed)?))
    }
    pub fn step(&mut self, steps: u32) -> String {
        m::json(&self.0.run(steps))
    }
    pub fn balances(&self) -> Vec<u64> {
        self.0.balances().to_vec()
    }
    pub fn checkpoint(&self) -> String {
        m::json(&self.0.checkpoint())
    }
    pub fn from_checkpoint(checkpoint: &str) -> Result<Exchange, String> {
        let checkpoint: m::ExchangeCheckpoint =
            serde_json::from_str(checkpoint).map_err(|error| error.to_string())?;
        crate::fits(checkpoint.balances.len() as u64)?;
        Ok(Self(m::Exchange::from_checkpoint(checkpoint)?))
    }
}
#[wasm_bindgen]
pub fn market(buyers: u32, stock: u32, seed: u64, events: u32) -> Result<String, String> {
    Ok(m::json(
        &m::Market::new(buyers, stock, seed)?.run_events(events)?,
    ))
}

/// Stateful market with scheduled restocks and individual event processing.
#[wasm_bindgen]
pub struct Market(m::Market);
#[wasm_bindgen]
impl Market {
    #[wasm_bindgen(constructor)]
    pub fn new(buyers: u32, stock: u32, seed: u64) -> Result<Market, String> {
        Ok(Self(m::Market::new(buyers, stock, seed)?))
    }
    pub fn restock(&mut self, time: u64, quantity: u32) -> Result<(), String> {
        self.0.restock(time, quantity)?;
        Ok(())
    }
    pub fn leave(&mut self, id: u32) -> bool {
        self.0.leave(id)
    }
    /// Return a JSON event with its time as a decimal string, or JSON null.
    pub fn next_event(&mut self) -> Result<String, String> {
        let event = self
            .0
            .next_event()?
            .map(|(time, event)| serde_json::json!({"time": time.to_string(), "event": event}));
        Ok(m::json(&event))
    }
    pub fn run_events(&mut self, limit: u32) -> Result<String, String> {
        Ok(m::json(&self.0.run_events(limit)?))
    }
    /// Process every event at or before `time` and advance the clock to `time`.
    /// Returns the same JSON statistics as `run_events`.
    pub fn run_until(&mut self, time: u64) -> Result<String, String> {
        Ok(m::json(&self.0.run_until(time)?))
    }
    /// Current simulation time as a BigInt, exact beyond 2^53.
    pub fn time(&self) -> u64 {
        self.0.time()
    }
}
